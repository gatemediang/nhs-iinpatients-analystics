"""Generate the TMDL semantic model for NHS HES Inpatient Analytics.

Run:  python powerbi/tools/build_model.py
Writes powerbi/NHS_HES_Inpatient.SemanticModel/. Used to scaffold the model as code;
after generation the TMDL folder (opened in Power BI Desktop) is the source of truth.
"""
from __future__ import annotations

import json
import os
import shutil
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# --public builds a copy without the RLS role, because Power BI blocks Publish to web for models with RLS.
PUBLIC = "--public" in __import__("sys").argv
SM = ROOT / ("NHS_HES_Inpatient_Public.SemanticModel" if PUBLIC else "NHS_HES_Inpatient.SemanticModel")
DEF = SM / "definition"
NS = uuid.UUID("5d0c4f7e-7a8c-4a55-9f0e-2c8a1f1b6a11")
T = "\t"


def tag(*parts: str) -> str:
    """Stable lineage tags so regenerating does not churn Git diffs."""
    return str(uuid.uuid5(NS, "|".join(parts)))


def q(name: str) -> str:
    """Quote a TMDL object name when needed."""
    if name.replace("_", "").isalnum() and not name[0].isdigit():
        return name
    return "'" + name.replace("'", "''") + "'"


def desc(text: str | None, indent: int) -> str:
    if not text:
        return ""
    return "".join(f"{T * indent}/// {line}\n" for line in text.strip().splitlines())


def block(code: str, indent: int) -> str:
    lines = code.strip("\n").splitlines()
    # strip common leading spaces
    pad = min((len(l) - len(l.lstrip(" ")) for l in lines if l.strip()), default=0)
    return "".join(f"{T * indent}{l[pad:]}\n" if l.strip() else "\n" for l in lines)


# ----------------------------------------------------------------------------
# Power Query
# ----------------------------------------------------------------------------
EXPRESSIONS = {
    "GitHubDataPath": dict(
        value='"gatemediang/nhs-iinpatients-analystics/main/data/" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]',
        description="Path on raw.githubusercontent.com to the repo's data folder (owner/repo/branch/data/). "
                    "Change the branch here to point the model at another version of the data. The host is fixed "
                    "in fnGetCsv so the Power BI Service sees a static data source and refreshes without a gateway.",
        result="Text"),
    "fnGetCsv": dict(
        value="""
        (fileName as text, optional encoding as nullable number) as table =>
        let
            Source = Web.Contents("https://raw.githubusercontent.com", [RelativePath = GitHubDataPath & fileName]),
            Csv = Csv.Document(Source, [Delimiter = ",", Encoding = if encoding = null then 65001 else encoding, QuoteStyle = QuoteStyle.Csv]),
            Promoted = Table.PromoteHeaders(Csv, [PromoteAllScalars = true])
        in
            Promoted
        """,
        description="Reads one CSV from the GitHub data folder and promotes headers. All columns arrive as text; each query types its own columns explicitly (no type inference).",
        result="Function"),
    "fnConformMeasure": dict(
        value="""
        (code as text) as text =>
        let
            Upper = Text.Upper(Text.Trim(code)),
            NoSum = if List.Contains({"FCE_DAY_CASES_SUM", "FCE_BED_DAYS_SUM"}, Upper)
                    or (Text.StartsWith(Upper, "SES_") and Text.EndsWith(Upper, "_SUM"))
                then Text.Start(Upper, Text.Length(Upper) - 4) else Upper,
            Age90 = if NoSum = "AGE_90_120_SUM" then "AGE_90_OVER_SUM" else NoSum
        in
            Age90
        """,
        description="Standardises HES measure codes across files: upper case (FCE_Sum vs FCE_SUM), drops the extra _Sum the procedure file adds to day case, bed day and zero-bed-day codes, and aligns the 90+ age code. Mirrors data/reference/measure_catalogue.csv.",
        result="Function"),
    "fnToNumber": dict(
        value="""
        (t as nullable text) as nullable number =>
            if t = null or Text.Trim(t) = "" or Text.Trim(t) = "*" then null
            else Number.FromText(Text.Remove(Text.Trim(t), ","), "en-US")
        """,
        description="Converts a HES value to a number. '*' (suppressed by NHS England) and blanks become null; thousands separators are removed.",
        result="Function"),
    "fnProperCase": dict(
        value="""
        (t as text) as text =>
        let
            P = Text.Proper(t),
            Fixes = {{"Nhs", "NHS"}, {" And ", " and "}, {" Of ", " of "}, {" The ", " the "}, {" For ", " for "},
                     {"'S ", "'s "}, {"Chec ", "CHEC "}, {"Aces ", "ACES "}, {"Spamedica", "SpaMedica"},
                     {"(Chippenham)", "(Chippenham)"}, {" At ", " at "}, {"Bmi ", "BMI "}, {"Ent ", "ENT "}},
            Out = List.Accumulate(Fixes, P, (s, f) => Text.Replace(s, f{0}, f{1}))
        in
            if Text.EndsWith(Out, "'S") then Text.Start(Out, Text.Length(Out) - 1) & "s" else Out
        """,
        description="Proper-cases upper-case NHS organisation names and restores acronyms (NHS, CHEC, ACES).",
        result="Function"),
}

STG_PLA = 'fnGetCsv("hosp-epis-stat-admi-pla-2024-25.csv", null)'

PQ = {}
PQ["fact_org_measure"] = f"""
let
    Source = {STG_PLA},
    Kept = Table.SelectColumns(Source, {{"ORG_CODE", "MEASURE", "MEASURE_VALUE"}}),
    Code = Table.AddColumn(Kept, "measure_code", each fnConformMeasure([MEASURE]), type text),
    Value = Table.AddColumn(Code, "value", each fnToNumber([MEASURE_VALUE]), type nullable number),
    Suppressed = Table.AddColumn(Value, "is_suppressed", each Text.Trim([MEASURE_VALUE]) = "*", type logical),
    Renamed = Table.RenameColumns(Suppressed, {{{{"ORG_CODE", "org_code"}}}}),
    Final = Table.SelectColumns(Renamed, {{"org_code", "measure_code", "value", "is_suppressed"}}),
    Typed = Table.TransformColumnTypes(Final, {{{{"org_code", type text}}}})
in
    Typed
"""

PQ["fact_national_breakdown"] = """
let
    Source = fnGetCsv("hosp-epis-stat-admi-oth-2024-25.csv", null),
    Category = Table.AddColumn(Source, "category", each Text.Upper(Text.Trim([Category])), type text),
    Key = Table.AddColumn(Category, "breakdown_key", each [category] & "|" & Text.Trim([Code]), type text),
    Code = Table.AddColumn(Key, "measure_code", each fnConformMeasure([Measure]), type text),
    Value = Table.AddColumn(Code, "value", each fnToNumber([Measure_Value]), type nullable number),
    Suppressed = Table.AddColumn(Value, "is_suppressed", each Text.Trim([Measure_Value]) = "*", type logical),
    Renamed = Table.RenameColumns(Suppressed, {{"Code", "breakdown_code"}}),
    Final = Table.SelectColumns(Renamed, {"category", "breakdown_code", "breakdown_key", "measure_code", "value", "is_suppressed"}),
    Typed = Table.TransformColumnTypes(Final, {{"breakdown_code", type text}})
in
    Typed
"""

PQ["fact_procedure"] = """
let
    Source = fnGetCsv("hosp-epis-stat-admi-proc-2024-25.csv", null),
    Key = Table.AddColumn(Source, "opcs_key", each Text.Trim([Category]) & "|" & Text.Trim([Code]), type text),
    Code = Table.AddColumn(Key, "measure_code", each fnConformMeasure([Measure]), type text),
    Value = Table.AddColumn(Code, "value", each fnToNumber([Measure Value]), type nullable number),
    Suppressed = Table.AddColumn(Value, "is_suppressed", each Text.Trim([Measure Value]) = "*", type logical),
    Final = Table.SelectColumns(Suppressed, {"opcs_key", "measure_code", "value", "is_suppressed"})
in
    Final
"""

PQ["fact_diagnosis"] = """
let
    Source = fnGetCsv("hosp-epis-stat-admi-diag-2024-25.csv", null),
    Key = Table.AddColumn(Source, "icd10_key", each Text.Trim([Category]) & "|" & Text.Trim([Code]), type text),
    Code = Table.AddColumn(Key, "measure_code", each fnConformMeasure([Attribute]), type text),
    Value = Table.AddColumn(Code, "value", each fnToNumber([Value]), type nullable number),
    Suppressed = Table.AddColumn(Value, "is_suppressed", each Text.Trim([Value]) = "*", type logical),
    Final = Table.SelectColumns(Suppressed, {"icd10_key", "measure_code", "value", "is_suppressed"})
in
    Final
"""

PROVIDER_TAB_COLUMNS = [
    "org_code", "org_description", "c3", "c4", "c5", "c6", "c7",
    "FCE_SUM", "FAE_SUM", "FCE_MALE_SUM", "FCE_FEMALE_SUM", "FCE_UNKNOWN_GENDER_SUM",
    "FAE_EMERGENCY_SUM", "FAE_WAITLIST_SUM", "FAE_PLANNED_SUM", "FAE_OTHER_SUM",
    "ELECDUR_CALC_MEAN", "ELECDUR_CALC_MEDIAN", "SPELDUR_CALC_MEAN", "SPELDUR_CALC_MEDIAN", "STARTAGE_CALC_MEAN",
    "AGE_0_SUM", "AGE_1_4_SUM", "AGE_5_9_SUM", "AGE_10_14_SUM", "AGE_15_SUM", "AGE_16_SUM", "AGE_17_SUM",
    "AGE_18_SUM", "AGE_19_SUM", "AGE_20_24_SUM", "AGE_25_29_SUM", "AGE_30_34_SUM", "AGE_35_39_SUM",
    "AGE_40_44_SUM", "AGE_45_49_SUM", "AGE_50_54_SUM", "AGE_55_59_SUM", "AGE_60_64_SUM", "AGE_65_69_SUM",
    "AGE_70_74_SUM", "AGE_75_79_SUM", "AGE_80_84_SUM", "AGE_85_89_SUM", "AGE_90_OVER_SUM",
    "FCE_DAY", "FCE_BED_DAYS", "SES_EMERGENCY_NDC_ZEPIDUR", "SES_ELECTIVE_NDC_ZEPIDUR", "SES_OTHER_NDC_ZEPIDUR",
]
PQ["fact_provider_table"] = """
let
    Source = Web.Contents("https://raw.githubusercontent.com", [RelativePath = GitHubDataPath & "hosp-epis-stat-admi-hosp-provider-2024-25-tab.csv"]),
    Csv = Csv.Document(Source, [Delimiter = ",", Columns = 50, Encoding = 1252, QuoteStyle = QuoteStyle.Csv]),
    Named = Table.RenameColumns(Csv, List.Zip({Table.ColumnNames(Csv), __COLS__})),
    DataRows = Table.SelectRows(Named, each [org_code] <> "" and [FCE_SUM] <> "" and Text.Start([org_code], 1) <> "*"
        and not Text.StartsWith([org_code], "Hospital provider")),
    Org = Table.TransformColumns(DataRows, {{"org_code", each if _ = "Total" then "ENGLAND" else Text.Trim(_), type text}}),
    Kept = Table.RemoveColumns(Org, {"org_description", "c3", "c4", "c5", "c6", "c7"}),
    Long = Table.UnpivotOtherColumns(Kept, {"org_code"}, "measure_code", "source_text"),
    Value = Table.AddColumn(Long, "value", each fnToNumber([source_text]), type nullable number),
    Suppressed = Table.AddColumn(Value, "is_suppressed", each Text.Trim([source_text]) = "*", type logical),
    Final = Table.SelectColumns(Suppressed, {"org_code", "measure_code", "value", "is_suppressed"}),
    Typed = Table.TransformColumnTypes(Final, {{"measure_code", type text}})
in
    Typed
""".replace("__COLS__", "{" + ", ".join(f'"{c}"' for c in PROVIDER_TAB_COLUMNS) + "}")

PQ["dim_organisation"] = f"""
let
    Source = {STG_PLA},
    Orgs = Table.Distinct(Table.SelectColumns(Source, {{"ORG_LEVEL", "ORG_CODE", "ORG_DESCRIPTION"}}), {{"ORG_CODE"}}),
    Ods = Table.SelectColumns(fnGetCsv("reference/ods_trusts.csv", null), {{"trust_code", "region_code"}}),
    Regions = Table.SelectRows(Orgs, each [ORG_LEVEL] = "REGION"),
    RegionNames = Table.AddColumn(Regions, "region_name", each
        if [ORG_CODE] = "Q99" then "Wales"
        else fnProperCase(Text.Replace([ORG_DESCRIPTION], " COMMISSIONING REGION", "")), type text),
    RegionLookup = Table.SelectColumns(RegionNames, {{"ORG_CODE", "region_name"}}),
    Clean = Table.AddColumn(Orgs, "org_code_clean", each Text.Replace([ORG_CODE], "-X", ""), type text),
    WithOds = Table.NestedJoin(Clean, {{"org_code_clean"}}, Ods, {{"trust_code"}}, "ods", JoinKind.LeftOuter),
    OdsRegion = Table.ExpandTableColumn(WithOds, "ods", {{"region_code"}}, {{"ods_region_code"}}),
    RegionCode = Table.AddColumn(OdsRegion, "region_code", each
        if [ORG_LEVEL] = "ENGLAND" then "ENGLAND"
        else if [ORG_LEVEL] = "REGION" then [ORG_CODE]
        else if [ods_region_code] <> null and [ods_region_code] <> "" then [ods_region_code]
        else "UNMAPPED", type text),
    WithRegionName = Table.NestedJoin(RegionCode, {{"region_code"}}, RegionLookup, {{"ORG_CODE"}}, "r", JoinKind.LeftOuter),
    RegionName = Table.ExpandTableColumn(WithRegionName, "r", {{"region_name"}}),
    RegionFinal = Table.AddColumn(RegionName, "region_name_final", each
        if [region_code] = "ENGLAND" then "England"
        else if [region_code] = "UNMAPPED" then "Independent sector / unmapped"
        else [region_name], type text),
    Name = Table.AddColumn(RegionFinal, "org_name", each
        if [ORG_LEVEL] = "ENGLAND" then "England"
        else if [ORG_LEVEL] = "REGION" then [region_name_final]
        else fnProperCase([ORG_DESCRIPTION]), type text),
    Upper = Table.AddColumn(Name, "u", each Text.Upper([ORG_DESCRIPTION]), type text),
    Independent = Table.AddColumn(Upper, "is_independent_sector", each [ORG_LEVEL] = "PROVIDER" and Text.Length([org_code_clean]) = 5, type logical),
    Group = Table.AddColumn(Independent, "provider_group", each
        if [ORG_LEVEL] <> "PROVIDER" then "Not a provider"
        else if Text.StartsWith([u], "CHEC ") then "CHEC"
        else if Text.Contains([u], "SPAMEDICA") then "SpaMedica"
        else if Text.Contains([u], "OPTEGRA") then "Optegra"
        else if Text.Contains([u], "NEWMEDICA") then "Newmedica"
        else if [is_independent_sector] then "Other independent sector"
        else if [region_code] <> "UNMAPPED" then "NHS trust"
        else "Other NHS (no ODS region)", type text),
    OrgType = Table.AddColumn(Group, "organisation_type", each
        if [ORG_LEVEL] = "ENGLAND" then "England"
        else if [ORG_CODE] = "Q99" then "Wales (region level)"
        else if [ORG_LEVEL] = "REGION" then "NHS England commissioning region"
        else if [is_independent_sector] then "Independent sector provider"
        else "NHS provider", type text),
    Wales = Table.AddColumn(OrgType, "is_wales", each [ORG_CODE] = "Q99", type logical),
    Chec = Table.AddColumn(Wales, "is_chec_site", each [provider_group] = "CHEC", type logical),
    LevelSort = Table.AddColumn(Chec, "org_level_sort", each
        if [ORG_LEVEL] = "ENGLAND" then 1 else if [ORG_LEVEL] = "REGION" then 2 else 3, Int64.Type),
    Label = Table.AddColumn(LevelSort, "org_label", each [org_name] & " (" & [ORG_CODE] & ")", type text),
    Renamed = Table.RenameColumns(Label, {{{{"ORG_LEVEL", "org_level"}}, {{"ORG_CODE", "org_code"}}}}),
    Final = Table.SelectColumns(Renamed, {{"org_code", "org_code_clean", "org_name", "org_label", "org_level", "org_level_sort",
        "organisation_type", "region_code", "region_name_final", "is_independent_sector", "is_wales", "provider_group", "is_chec_site"}}),
    Out = Table.RenameColumns(Final, {{{{"region_name_final", "region_name"}}}})
in
    Out
"""

PQ["dim_measure"] = """
let
    Source = fnGetCsv("reference/measure_catalogue.csv", null),
    Typed = Table.TransformColumnTypes(Source, {{"measure_code", type text}, {"measure_name", type text},
        {"measure_group", type text}, {"measure_group_sort", Int64.Type}, {"unit", type text}, {"measure_sort", Int64.Type}})
in
    Typed
"""

PQ["dim_wait_band"] = """
let
    Source = fnGetCsv("reference/wait_bands.csv", null),
    Typed = Table.TransformColumnTypes(Source, {{"measure_code", type text}, {"wait_band", type text}, {"wait_band_sort", Int64.Type},
        {"months_lower", Int64.Type}, {"months_upper", Int64.Type}, {"wait_band_group", type text}, {"wait_band_group_sort", Int64.Type},
        {"is_long_wait_6m_plus", type text}}),
    Flag = Table.TransformColumns(Typed, {{"is_long_wait_6m_plus", each _ = "Y", type logical}})
in
    Flag
"""

PQ["dim_age_band"] = """
let
    Source = fnGetCsv("reference/age_bands.csv", null),
    Typed = Table.TransformColumnTypes(Source, {{"measure_code", type text}, {"age_band", type text}, {"age_band_sort", Int64.Type},
        {"age_lower", Int64.Type}, {"age_group_broad", type text}, {"age_group_broad_sort", Int64.Type}, {"life_stage", type text},
        {"life_stage_sort", Int64.Type}, {"age_band_summary", type text}, {"age_band_summary_sort", Int64.Type}})
in
    Typed
"""

PQ["dim_external_cause"] = """
let
    Source = fnGetCsv("reference/external_causes.csv", null),
    Typed = Table.TransformColumnTypes(Source, {{"measure_code", type text}, {"external_cause", type text}, {"sort_order", Int64.Type}})
in
    Typed
"""

PQ["dim_imd_decile"] = """
let
    Source = fnGetCsv("reference/imd_deciles.csv", null),
    Typed = Table.TransformColumnTypes(Source, {{"breakdown_key", type text}, {"imd_decile", type text}, {"decile_number", Int64.Type},
        {"imd_short_label", type text}, {"deprivation_half", type text}}),
    Upper = Table.TransformColumns(Typed, {{"breakdown_key", Text.Upper, type text}})
in
    Upper
"""

PQ["dim_ethnicity"] = """
let
    Source = fnGetCsv("reference/ethnicity.csv", null),
    Typed = Table.TransformColumnTypes(Source, {{"breakdown_key", type text}, {"ethnicity", type text}, {"ethnicity_sort", Int64.Type},
        {"ethnic_group_broad", type text}, {"ethnic_group_broad_sort", Int64.Type}, {"is_not_stated", type text}}),
    Flag = Table.TransformColumns(Typed, {{"is_not_stated", each _ = "Y", type logical}})
in
    Flag
"""

PQ["dim_specialty"] = f"""
let
    Pla = Table.SelectRows({STG_PLA}, each [MEASURE_TYPE] = "FCE main specialty consultant"),
    PlaCodes = Table.FromColumns({{List.Distinct(List.Transform(Pla[MEASURE], Text.Trim))}}, {{"specialty_code"}}),
    Oth = Table.SelectRows(fnGetCsv("hosp-epis-stat-admi-oth-2024-25.csv", null), each Text.Upper([Category]) = "MAINSPEF"),
    OthCodes = Table.FromColumns({{List.Distinct(List.Transform(Oth[Code], Text.Trim))}}, {{"specialty_code"}}),
    Codes = Table.Distinct(Table.Combine({{PlaCodes, OthCodes}})),
    Seed = Table.SelectColumns(fnGetCsv("reference/main_specialty.csv", null), {{"specialty_code", "specialty_name"}}),
    Joined = Table.ExpandTableColumn(Table.NestedJoin(Codes, {{"specialty_code"}}, Seed, {{"specialty_code"}}, "s", JoinKind.LeftOuter), "s", {{"specialty_name"}}),
    Name = Table.ReplaceValue(Joined, each [specialty_name], each if [specialty_name] <> null then [specialty_name]
        else if [specialty_code] = "&" then "Not known" else null, Replacer.ReplaceValue, {{"specialty_name"}}),
    Label = Table.AddColumn(Name, "specialty", each [specialty_code] & " " & (if [specialty_name] = null then "(no description in seed)" else [specialty_name]), type text),
    Key = Table.AddColumn(Label, "breakdown_key", each "MAINSPEF|" & [specialty_code], type text),
    Typed = Table.TransformColumnTypes(Key, {{{{"specialty_code", type text}}, {{"specialty_name", type text}}}})
in
    Typed
"""

PQ["dim_procedure_group"] = """
let
    Seed = Table.SelectRows(fnGetCsv("reference/opcs4_chapters.csv", null), each [hes_procedure_group_code] <> ""),
    Groups = Table.SelectColumns(Seed, {"hes_procedure_group_code", "chapter_letter", "chapter_name", "chapter_sort"}),
    NoProc = #table({"hes_procedure_group_code", "chapter_letter", "chapter_name", "chapter_sort"}, {{"NO_PROCEDURE_SUM", "-", "No procedure recorded", "99"}}),
    All = Table.Combine({Groups, NoProc}),
    Renamed = Table.RenameColumns(All, {{"hes_procedure_group_code", "measure_code"}, {"chapter_name", "procedure_group"}, {"chapter_sort", "procedure_group_sort"}}),
    Label = Table.AddColumn(Renamed, "procedure_group_label", each if [chapter_letter] = "-" then [procedure_group] else [procedure_group] & " (" & [chapter_letter] & ")", type text),
    Typed = Table.TransformColumnTypes(Label, {{"measure_code", type text}, {"chapter_letter", type text}, {"procedure_group", type text}, {"procedure_group_sort", Int64.Type}})
in
    Typed
"""

PQ["dim_diagnosis_chapter"] = """
let
    Seed = fnGetCsv("reference/icd10_chapters.csv", null),
    Code = Table.AddColumn(Seed, "measure_code", each Text.Upper([chapter_code]), type text),
    Label = Table.AddColumn(Code, "chapter_label", each [chapter_short_name] & " (" & [code_from] & "-" & [code_to] & ")", type text),
    Final = Table.SelectColumns(Label, {"measure_code", "chapter_number", "chapter_sort", "chapter_name", "chapter_short_name", "chapter_label", "code_from", "code_to"}),
    Typed = Table.TransformColumnTypes(Final, {{"chapter_number", type text}, {"chapter_sort", Int64.Type}, {"chapter_name", type text},
        {"chapter_short_name", type text}, {"code_from", type text}, {"code_to", type text}})
in
    Typed
"""

PQ["dim_opcs"] = """
let
    Source = fnGetCsv("hosp-epis-stat-admi-proc-2024-25.csv", null),
    Keys = Table.Distinct(Table.SelectColumns(Source, {"Category", "Code"})),
    Key = Table.AddColumn(Keys, "opcs_key", each Text.Trim([Category]) & "|" & Text.Trim([Code]), type text),
    Level = Table.AddColumn(Key, "code_level", each if [Category] = "OPERTN_3_01" then "3-character" else "4-character", type text),
    Code3 = Table.AddColumn(Level, "opcs_3char", each if [Code] = "-" or [Code] = "&" then [Code] else Text.Start([Code], 3), type text),
    Letter = Table.AddColumn(Code3, "chapter_letter", each if [Code] = "-" or [Code] = "&" then null else Text.Start([Code], 1), type text),
    Seed = Table.SelectColumns(fnGetCsv("reference/opcs4_chapters.csv", null), {"chapter_letter", "chapter_name"}),
    Joined = Table.ExpandTableColumn(Table.NestedJoin(Letter, {"chapter_letter"}, Seed, {"chapter_letter"}, "c", JoinKind.LeftOuter), "c", {"chapter_name"}, {"opcs_chapter"}),
    Chapter = Table.ReplaceValue(Joined, each [opcs_chapter], each if [Code] = "-" then "No procedure recorded" else if [Code] = "&" then "Not known" else [opcs_chapter], Replacer.ReplaceValue, {"opcs_chapter"}),
    Renamed = Table.RenameColumns(Chapter, {{"Code", "opcs_code"}}),
    Final = Table.SelectColumns(Renamed, {"opcs_key", "opcs_code", "code_level", "opcs_3char", "chapter_letter", "opcs_chapter"}),
    Typed = Table.TransformColumnTypes(Final, {{"opcs_code", type text}, {"opcs_chapter", type text}})
in
    Typed
"""

PQ["dim_icd10"] = """
let
    Source = fnGetCsv("hosp-epis-stat-admi-diag-2024-25.csv", null),
    Keys = Table.Distinct(Table.SelectColumns(Source, {"Category", "Code"})),
    Key = Table.AddColumn(Keys, "icd10_key", each Text.Trim([Category]) & "|" & Text.Trim([Code]), type text),
    Level = Table.AddColumn(Key, "code_level", each if [Category] = "DIAG_3_01" then "3-character" else "4-character", type text),
    Code3 = Table.AddColumn(Level, "icd10_3char", each Text.Start(Text.Trim([Code]), 3), type text),
    Chapters = Table.Buffer(fnGetCsv("reference/icd10_chapters.csv", null)),
    Match = Table.AddColumn(Code3, "chapter", each
        let c = [icd10_3char], hit = Table.SelectRows(Chapters, (r) => c >= r[code_from] and c <= r[code_to])
        in if Table.RowCount(hit) = 0 then null else hit{0}),
    Expanded = Table.ExpandRecordColumn(Match, "chapter", {"chapter_code", "chapter_short_name", "chapter_sort"}, {"chapter_code", "icd10_chapter", "icd10_chapter_sort"}),
    Chapter = Table.ReplaceValue(Expanded, null, "Not mapped", Replacer.ReplaceValue, {"icd10_chapter"}),
    Sort = Table.ReplaceValue(Chapter, null, "99", Replacer.ReplaceValue, {"icd10_chapter_sort"}),
    Renamed = Table.RenameColumns(Sort, {{"Code", "icd10_code"}}),
    Final = Table.SelectColumns(Renamed, {"icd10_key", "icd10_code", "code_level", "icd10_3char", "chapter_code", "icd10_chapter", "icd10_chapter_sort"}),
    Typed = Table.TransformColumnTypes(Final, {{"icd10_code", type text}, {"chapter_code", type text}, {"icd10_chapter", type text}, {"icd10_chapter_sort", Int64.Type}})
in
    Typed
"""

DQ_CHECKS = [
    # id, group, name, expected, tolerance, unit
    (1, "Control total", "England FCEs", 22555615, 0, "count"),
    (2, "Control total", "England FAEs", 18468856, 0, "count"),
    (3, "Control total", "England day case FCEs", 8661338, 0, "count"),
    (4, "Control total", "England emergency FAEs", 6614976, 0, "count"),
    (5, "Control total", "England waiting list FAEs", 7322118, 0, "count"),
    (6, "Control total", "England planned FAEs", 2638492, 0, "count"),
    (7, "Control total", "England mean elective wait (days)", 83.6, 0.001, "days"),
    (8, "Control total", "England median elective wait (days)", 34, 0, "days"),
    (9, "Control total", "England waited 18 months plus", 72587, 0, "count"),
    (10, "Control total", "South West waited 18 months plus", 31415, 0, "count"),
    (11, "Control total", "RH8 waited 18 months plus", 27640, 0, "count"),
    (12, "Control total", "Most deprived decile emergency FAEs", 832523, 0, "count"),
    (13, "Control total", "Least deprived decile emergency FAEs", 521340, 0, "count"),
    (14, "Control total", "Deprivation emergency ratio", 1.60, 0.005, "ratio"),
    (15, "Control total", "Waiting list to planned admission ratio", 2.78, 0.005, "ratio"),
    (16, "Reconciliation", "Provider FCEs sum vs England (rounded values)", 22555615, 0.005, "count"),
    (17, "Reconciliation", "Provider 18m+ sum vs England (rounded values)", 72587, 0.005, "count"),
    (18, "Reconciliation", "Wait bands sum (England, about 6.1m)", 6096562, 0, "count"),
    (19, "Reconciliation", "Provider table England FCEs vs planning file", 22555615, 0, "count"),
    (20, "Reconciliation", "Diagnosis file 3-char FCEs vs England", 22555615, 0, "count"),
    (21, "Reconciliation", "Procedure file 3-char FCEs vs England", 22555615, 0, "count"),
    (22, "Row count", "Planning file rows (pla)", 66323, 0, "rows"),
    (23, "Row count", "Other breakdowns rows (oth)", 27969, 0, "rows"),
    (24, "Row count", "Procedure rows (proc)", 369250, 0, "rows"),
    (25, "Row count", "Diagnosis rows (diag)", 508002, 0, "rows"),
    (26, "Row count", "Suppressed values in planning file", 5231, 0, "rows"),
]
PQ["dq_control_total"] = "let\n    Source = #table(\n        type table [check_id = Int64.Type, check_group = text, check_name = text, expected_value = number, tolerance_pct = number, unit = text],\n        {\n" + \
    ",\n".join(f'            {{{i}, "{g}", "{n}", {e}, {t}, "{u}"}}' for i, g, n, e, t, u in DQ_CHECKS) + \
    "\n        })\nin\n    Source\n"

PQ["security_user_region"] = """
let
    Source = #table(
        type table [user_principal_name = text, region_name = text],
        {
            {"south.west.manager@example.org", "South West"},
            {"north.west.manager@example.org", "North West"},
            {"london.manager@example.org", "London"}
        })
in
    Source
"""

PQ["_Measures"] = """
let
    Source = #table(type table [measure_table = text], {})
in
    Source
"""

# ----------------------------------------------------------------------------
# Table definitions: (name, description, columns, hidden?)
# column: (name, dtype, description, hidden, extra dict)
# ----------------------------------------------------------------------------
S, I, D, B = "string", "int64", "double", "boolean"


def c(name, dtype, description, hidden=False, **kw):
    return dict(name=name, dtype=dtype, description=description, hidden=hidden, **kw)


TABLES = [
    dict(name="_Measures", description="Container for every report measure, organised in display folders 01 to 09 (99 Helpers hidden).",
         columns=[c("measure_table", S, "Placeholder column so the table can hold measures.", True)]),
    dict(name="fact_org_measure", description="Planning file (hosp-epis-stat-admi-pla). One row per organisation x measure for England, the 7 NHS England commissioning regions, Wales (Q99) and 592 providers. Values stay at the grain NHS England published; '*' suppression is null with is_suppressed = TRUE.",
         columns=[c("org_code", S, "Organisation code as published (keeps the -X suffix). Joins to dim_organisation.", True),
                  c("measure_code", S, "Standardised (upper case) HES measure code. Joins to dim_measure and the measure-keyed dimensions.", True),
                  c("value", D, "Published value. Null when suppressed. Counts at provider level are rounded by NHS England (often to the nearest 5).", True, summarize="sum"),
                  c("is_suppressed", B, "TRUE when NHS England replaced the value with '*' to protect patient confidentiality.", True)]),
    dict(name="fact_national_breakdown", description="Other breakdowns file (hosp-epis-stat-admi-oth). England only: IMD decile, ethnicity, main specialty, treatment function and external cause, each by measure.",
         columns=[c("category", S, "Breakdown category: IMD_DECILE, ETHNICITY, MAINSPEF, TRETSPEF or CAUSE_3.", True),
                  c("breakdown_code", S, "Code or label within the category as published.", True),
                  c("breakdown_key", S, "category|code. Joins to dim_imd_decile, dim_ethnicity and dim_specialty.", True),
                  c("measure_code", S, "Standardised HES measure code.", True),
                  c("value", D, "Published value; null when suppressed.", True, summarize="sum"),
                  c("is_suppressed", B, "TRUE when suppressed by NHS England.", True)]),
    dict(name="fact_procedure", description="Procedures file (hosp-epis-stat-admi-proc). England only, by OPCS-4 main procedure code at 3 and 4 characters. Cannot be split by provider.",
         columns=[c("opcs_key", S, "Category|code. Joins to dim_opcs.", True),
                  c("measure_code", S, "Standardised HES measure code.", True),
                  c("value", D, "Published value; null when suppressed.", True, summarize="sum"),
                  c("is_suppressed", B, "TRUE when suppressed by NHS England.", True)]),
    dict(name="fact_diagnosis", description="Diagnoses file (hosp-epis-stat-admi-diag). England only, by ICD-10 primary diagnosis at 3 and 4 characters.",
         columns=[c("icd10_key", S, "Category|code. Joins to dim_icd10.", True),
                  c("measure_code", S, "Standardised HES measure code.", True),
                  c("value", D, "Published value; null when suppressed.", True, summarize="sum"),
                  c("is_suppressed", B, "TRUE when suppressed by NHS England.", True)]),
    dict(name="fact_provider_table", description="Presentation provider table (hosp-epis-stat-admi-hosp-provider-tab), reshaped from its wide multi-row-header layout to one row per organisation x measure. Used only to reconcile against the planning file on the Data Quality page.",
         columns=[c("org_code", S, "Organisation code (the 'Total' row is mapped to ENGLAND).", True),
                  c("measure_code", S, "Planning-file measure code this column corresponds to.", True),
                  c("value", D, "Published value; null when suppressed. Mean and median waits are rounded to whole days in this file.", True, summarize="sum"),
                  c("is_suppressed", B, "TRUE when suppressed by NHS England.", True)]),
    dict(name="dim_organisation", description="One row per organisation in the planning file: England, regions, Wales and providers. Provider regions come from the NHS ODS trust list (data/reference/ods_trusts.csv); providers with no ODS match, mostly independent sector sites, are 'Independent sector / unmapped' rather than guessed.",
         columns=[c("org_code", S, "Organisation code as published by NHS England (keeps the -X suffix, e.g. RJ1-X).", dataCategory=None),
                  c("org_code_clean", S, "Organisation code with the -X suffix removed, for joins to NHS ODS reference data.", True),
                  c("org_name", S, "Organisation name in proper case."),
                  c("org_label", S, "Organisation name with code, for tables and slicers."),
                  c("org_level", S, "ENGLAND, REGION or PROVIDER.", sort="org_level_sort"),
                  c("org_level_sort", I, "Sort order for org_level.", True),
                  c("organisation_type", S, "England, NHS England commissioning region, Wales (region level), NHS provider or Independent sector provider."),
                  c("region_code", S, "NHS England region code (Y56-Y63). ENGLAND for the national row, Q99 for Wales, UNMAPPED when the provider has no ODS region."),
                  c("region_name", S, "NHS England commissioning region. Wales is shown separately and excluded from regional comparisons. Unmapped providers are 'Independent sector / unmapped'."),
                  c("is_independent_sector", B, "TRUE for 5-character provider codes, which are mostly independent sector sites."),
                  c("is_wales", B, "TRUE for Q99 Wales, published at region level but not an English commissioning region."),
                  c("provider_group", S, "Provider grouping for benchmarking: CHEC, SpaMedica, Optegra, Newmedica, Other independent sector, NHS trust, Other NHS (no ODS region). 'Not a provider' for England and region rows."),
                  c("is_chec_site", B, "TRUE for the 27 CHEC sites (provider names starting 'CHEC ').")]),
    dict(name="dim_measure", description="HES measure catalogue (data/reference/measure_catalogue.csv): readable names, groups and units for every standardised measure code across the five files.",
         columns=[c("measure_code", S, "Standardised (upper case) HES measure code."),
                  c("measure_name", S, "Plain-English measure name.", sort="measure_sort"),
                  c("measure_group", S, "Measure group, e.g. Activity, Admission method, Wait band, Age band, Diagnosis chapter.", sort="measure_group_sort"),
                  c("measure_group_sort", I, "Sort order for measure_group.", True),
                  c("unit", S, "count, days or years."),
                  c("measure_sort", I, "Sort order for measure_name.", True)]),
    dict(name="dim_wait_band", description="The eight HES time-waited bands. They count elective admissions during the year by how long the patient waited from decision to admit. They are completed waits, not the current waiting list.",
         columns=[c("measure_code", S, "HES measure code for the band.", True),
                  c("wait_band", S, "Wait band label.", sort="wait_band_sort"),
                  c("wait_band_sort", I, "Sort order for wait_band.", True),
                  c("months_lower", I, "Lower bound of the band in months.", True),
                  c("months_upper", I, "Upper bound of the band in months (blank for 18 months plus).", True),
                  c("wait_band_group", S, "Six-band grouping used on the website (1-3 and 6-12 months combined).", sort="wait_band_group_sort"),
                  c("wait_band_group_sort", I, "Sort order for wait_band_group.", True),
                  c("is_long_wait_6m_plus", B, "TRUE for bands of 6 months or more.")]),
    dict(name="dim_age_band", description="HES age bands at the start of the episode with broader groupings.",
         columns=[c("measure_code", S, "HES measure code for the age band.", True),
                  c("age_band", S, "Published age band.", sort="age_band_sort"),
                  c("age_band_sort", I, "Sort order for age_band.", True),
                  c("age_lower", I, "Lower bound of the band in years.", True),
                  c("age_group_broad", S, "0-17, 18-64, 65-74, 75+.", sort="age_group_broad_sort"),
                  c("age_group_broad_sort", I, "Sort order.", True),
                  c("life_stage", S, "Under 16, 16-64, 65-74, 75+.", sort="life_stage_sort"),
                  c("life_stage_sort", I, "Sort order.", True),
                  c("age_band_summary", S, "Eleven-band grouping used on the website.", sort="age_band_summary_sort"),
                  c("age_band_summary_sort", I, "Sort order.", True)]),
    dict(name="dim_external_cause", description="First external cause groups for finished admission episodes (planning file).",
         columns=[c("measure_code", S, "HES measure code.", True),
                  c("external_cause", S, "External cause group.", sort="sort_order"),
                  c("sort_order", I, "Sort order.", True)]),
    dict(name="dim_imd_decile", description="Index of Multiple Deprivation deciles of the patient's area of residence. Decile 1 is the most deprived 10%. Deciles hold roughly equal populations, so crude counts are a fair first comparison; figures are not age-standardised.",
         columns=[c("breakdown_key", S, "Key to fact_national_breakdown.", True),
                  c("imd_decile", S, "IMD decile as published.", sort="decile_number"),
                  c("decile_number", I, "1 = most deprived, 10 = least deprived."),
                  c("imd_short_label", S, "Short axis label (D1 most ... D10 least).", sort="decile_number"),
                  c("deprivation_half", S, "More or less deprived half.")]),
    dict(name="dim_ethnicity", description="Ethnic category as recorded in HES, with broad groups.",
         columns=[c("breakdown_key", S, "Key to fact_national_breakdown.", True),
                  c("ethnicity", S, "Ethnic category as published.", sort="ethnicity_sort"),
                  c("ethnicity_sort", I, "Sort order.", True),
                  c("ethnic_group_broad", S, "Broad ethnic group; Not stated and Not known are grouped together.", sort="ethnic_group_broad_sort"),
                  c("ethnic_group_broad_sort", I, "Sort order.", True),
                  c("is_not_stated", B, "TRUE for Not stated and Not known.")]),
    dict(name="dim_specialty", description="Main specialty of the consultant (NHS Data Dictionary MAIN SPECIALTY CODE, data/reference/main_specialty.csv). Codes in HES without a description in the seed are left without one.",
         columns=[c("specialty_code", S, "Main specialty code. Joins to planning-file measure codes."),
                  c("specialty_name", S, "NHS Data Dictionary description."),
                  c("specialty", S, "Code and description, for axes and slicers."),
                  c("breakdown_key", S, "MAINSPEF|code, key to fact_national_breakdown.", True)]),
    dict(name="dim_procedure_group", description="Planning-file procedure groups (MEASURE_TYPE 'FCE procedure'), which correspond to OPCS-4 chapters. This is the only procedure split available by provider.",
         columns=[c("measure_code", S, "HES measure code, e.g. EYE_SUM.", True),
                  c("chapter_letter", S, "OPCS-4 chapter letter."),
                  c("procedure_group", S, "OPCS-4 chapter name.", sort="procedure_group_sort"),
                  c("procedure_group_sort", I, "Sort order.", True),
                  c("procedure_group_label", S, "Chapter name with letter.", sort="procedure_group_sort")]),
    dict(name="dim_diagnosis_chapter", description="ICD-10 chapters used for primary-diagnosis admissions in the planning file (data/reference/icd10_chapters.csv).",
         columns=[c("measure_code", S, "HES measure code, e.g. C00_D48.", True),
                  c("chapter_number", S, "ICD-10 chapter number (Roman).", sort="chapter_sort"),
                  c("chapter_sort", I, "Sort order.", True),
                  c("chapter_name", S, "ICD-10 chapter title.", sort="chapter_sort"),
                  c("chapter_short_name", S, "Short chapter name.", sort="chapter_sort"),
                  c("chapter_label", S, "Short name with code range.", sort="chapter_sort"),
                  c("code_from", S, "First code in the chapter.", True),
                  c("code_to", S, "Last code in the chapter.", True)]),
    dict(name="dim_opcs", description="OPCS-4 main procedure codes found in the procedures file, with chapter. Code descriptions are not included because no verified source is held in the repo.",
         columns=[c("opcs_key", S, "Key to fact_procedure.", True),
                  c("opcs_code", S, "OPCS-4 code; '-' means no procedure, '&' not known."),
                  c("code_level", S, "3-character or 4-character."),
                  c("opcs_3char", S, "3-character code."),
                  c("chapter_letter", S, "OPCS-4 chapter letter."),
                  c("opcs_chapter", S, "OPCS-4 chapter name.")]),
    dict(name="dim_icd10", description="ICD-10 primary diagnosis codes found in the diagnoses file, mapped to chapter by code range.",
         columns=[c("icd10_key", S, "Key to fact_diagnosis.", True),
                  c("icd10_code", S, "ICD-10 code as published."),
                  c("code_level", S, "3-character or 4-character."),
                  c("icd10_3char", S, "3-character code."),
                  c("chapter_code", S, "Chapter code range, e.g. C00_D48.", True),
                  c("icd10_chapter", S, "ICD-10 chapter short name.", sort="icd10_chapter_sort"),
                  c("icd10_chapter_sort", I, "Sort order.", True)]),
    dict(name="dq_control_total", description="Expected control totals, reconciliations and row counts from the project brief. The DQ measures compute the actual value for each check from the model so the Data Quality page shows PASS or FAIL.",
         columns=[c("check_id", I, "Check identifier.", True),
                  c("check_group", S, "Control total, Reconciliation or Row count."),
                  c("check_name", S, "What is being checked.", sort="check_id"),
                  c("expected_value", D, "Expected value from the brief or source file.", True, summarize="sum"),
                  c("tolerance_pct", D, "Allowed relative difference (0.005 = 0.5% for rounded provider sums).", True, summarize="none", fmt="0.0%"),
                  c("unit", S, "count, days, ratio or rows.")]),
    dict(name="security_user_region", description="Row-level security mapping for the Region Manager role: which NHS England region each user may see. Example addresses only; replace with real users in the Service.",
         columns=[c("user_principal_name", S, "User sign-in (UPN)."),
                  c("region_name", S, "Region the user may see.")], hidden=True),
]

# Field parameter / what-if tables are defined separately below.

# ----------------------------------------------------------------------------
# Measures
# ----------------------------------------------------------------------------
MEASURES: list[dict] = []


def m(name, folder, fmt, expr, description, hidden=False):
    MEASURES.append(dict(name=name, folder=folder, fmt=fmt, expr=expr, description=description, hidden=hidden))


def org(code):
    return f'CALCULATE ( [_Org Value], dim_measure[measure_code] = "{code}" )'


H = "99 Helpers"
m("_Org Level", H, None, """
VAR _explicitOrg =
    ISFILTERED ( dim_organisation[org_code] ) || ISFILTERED ( dim_organisation[org_name] )
        || ISFILTERED ( dim_organisation[org_label] ) || ISFILTERED ( dim_organisation[org_level] )
        || ISFILTERED ( dim_organisation[org_code_clean] ) || ISFILTERED ( dim_organisation[organisation_type] )
VAR _providerAttribute =
    ISFILTERED ( dim_organisation[provider_group] ) || ISFILTERED ( dim_organisation[is_independent_sector] )
        || ISFILTERED ( dim_organisation[is_chec_site] )
VAR _regionAttribute =
    ISFILTERED ( dim_organisation[region_name] ) || ISFILTERED ( dim_organisation[region_code] )
        || ISFILTERED ( dim_organisation[is_wales] )
VAR _englandVisible =
    NOT ISEMPTY ( CALCULATETABLE ( dim_organisation, dim_organisation[org_level] = "ENGLAND" ) )
RETURN
    SWITCH (
        TRUE (),
        _explicitOrg, BLANK (),
        _providerAttribute, "PROVIDER",
        _regionAttribute, "REGION",
        _englandVisible, "ENGLAND",
        "REGION"
    )
""", "Decides which organisation level a planning-file measure reads, so England, region and provider rows are never added together. Blank = an organisation or level is filtered explicitly (use the rows in context). PROVIDER when a provider attribute is filtered. REGION when only a region is filtered, or under RLS when the England row is hidden. Otherwise ENGLAND.", True)
m("_Org Value", H, "#,##0", """
VAR _level = [_Org Level]
RETURN
    IF (
        ISBLANK ( _level ),
        SUM ( fact_org_measure[value] ),
        CALCULATE ( SUM ( fact_org_measure[value] ), dim_organisation[org_level] = _level )
    )
""", "Sum of planning-file values at the organisation level chosen by [_Org Level]. Every planning-file measure is built on this.", True)
m("_Breakdown Value", H, "#,##0", "SUM ( fact_national_breakdown[value] )", "Sum of England-level breakdown values (oth file). Always constrain the category.", True)
m("_Procedure Value", H, "#,##0", "SUM ( fact_procedure[value] )", "Sum of England-level procedure values (proc file).", True)
m("_Diagnosis Value", H, "#,##0", "SUM ( fact_diagnosis[value] )", "Sum of England-level diagnosis values (diag file).", True)
m("_Planning Value Raw", H, "#,##0", "SUM ( fact_org_measure[value] )", "Planning-file values summed exactly as filtered, with no organisation-level logic. For data quality reconciliation only.", True)

F1 = "01 Activity"
m("Total FCEs", F1, "#,##0", org("FCE_SUM"), "Finished consultant episodes (FCE_SUM). An FCE is a continuous period of care under one consultant; one admission can contain several FCEs.")
m("Total FAEs", F1, "#,##0", org("FAE_SUM"), "Finished admission episodes (FAE_SUM): the first FCE of each admission, so roughly the number of admissions.")
m("Total Bed Days", F1, "#,##0", org("FCE_BED_DAYS"), "Bed days across all FCEs (FCE_BED_DAYS).")
m("Ordinary FCEs", F1, "#,##0", org("FCE_ORDINARY"), "Ordinary (overnight or longer) FCEs (FCE_ORDINARY).")
m("Bed Days per FCE", F1, "0.00", "DIVIDE ( [Total Bed Days], [Total FCEs] )", "Bed days divided by FCEs. Reflects case mix as much as efficiency.")
m("FCEs per FAE", F1, "0.00", "DIVIDE ( [Total FCEs], [Total FAEs] )", "Average consultant episodes per admission.")
m("Provider Count", F1, "#,##0", """
COUNTROWS (
    CALCULATETABLE (
        VALUES ( fact_org_measure[org_code] ),
        dim_organisation[org_level] = "PROVIDER",
        dim_measure[measure_code] = "FCE_SUM",
        NOT ISBLANK ( fact_org_measure[value] )
    )
)
""", "Providers in the current filter with a published (non-suppressed) FCE count.")

F2 = "02 Admission Method"
m("Emergency Admissions", F2, "#,##0", org("FAE_EMERGENCY_SUM"), "Emergency finished admission episodes (FAE_EMERGENCY_SUM).")
m("Waiting List Admissions", F2, "#,##0", org("FAE_WAITLIST_SUM"), "Elective admissions from the waiting list (FAE_WAITLIST_SUM).")
m("Planned Admissions", F2, "#,##0", org("FAE_PLANNED_SUM"), "Planned elective admissions, e.g. scheduled repeat procedures (FAE_PLANNED_SUM). A separate admission type, not spare capacity.")
m("Other Admissions", F2, "#,##0", org("FAE_OTHER_SUM"), "Other admission methods, e.g. maternity and transfers (FAE_OTHER_SUM).")
m("Elective Admissions", F2, "#,##0", "[Waiting List Admissions] + [Planned Admissions]", "Waiting list plus planned admissions.")
m("Emergency Rate %", F2, "0.0%", "DIVIDE ( [Emergency Admissions], [Total FAEs] )", "Emergency admissions as a share of all FAEs. England 35.8%.")
m("Elective % of Admissions", F2, "0.0%", "DIVIDE ( [Elective Admissions], [Total FAEs] )", "Waiting list plus planned admissions as a share of all FAEs.")
m("Waiting List to Planned Admission Ratio", F2, "0.00", "DIVIDE ( [Waiting List Admissions], [Planned Admissions] )", "Waiting list admissions divided by planned admissions (England 7,322,118 / 2,638,492 = 2.78). Describes the mix of elective admissions; planned admissions are a separate admission type, not spare capacity.")
m("Emergency Admissions per 100 FCEs", F2, "0.0", "DIVIDE ( [Emergency Admissions], [Total FCEs] ) * 100", "Emergency FAEs per 100 FCEs. No national threshold exists; use for comparison only.")
m("Zero Bed Day Emergency Spells", F2, "#,##0", org("SES_EMERGENCY_NDC_ZEPIDUR"), "Emergency spells with zero bed days that are not day cases (SES_EMERGENCY_NDC_ZEPIDUR), e.g. same-day emergency care discharges.")
m("Admission Method Share %", F2, "0.0%", """
VAR _total = [Total FAEs]
RETURN
    DIVIDE ( CALCULATE ( [_Org Value], KEEPFILTERS ( dim_measure[measure_group] = "Admission method" ) ), _total )
""", "Share of FAEs by admission method; use with dim_measure[measure_name] filtered to the Admission method group.")
m("Admissions by Method", F2, "#,##0", 'CALCULATE ( [_Org Value], KEEPFILTERS ( dim_measure[measure_group] = "Admission method" ) )', "FAEs by admission method; put dim_measure[measure_name] on the axis.")

F3 = "03 Elective Waits"
m("Mean Elective Wait (Days)", F3, "0.0", """
VAR _level = [_Org Level]
VAR _orgs =
    CALCULATETABLE (
        VALUES ( dim_organisation[org_code] ),
        KEEPFILTERS ( FILTER ( ALL ( dim_organisation[org_level] ), ISBLANK ( _level ) || dim_organisation[org_level] = _level ) )
    )
VAR _perOrg =
    ADDCOLUMNS (
        _orgs,
        "@mean", CALCULATE ( SUM ( fact_org_measure[value] ), dim_measure[measure_code] = "ELECDUR_CALC_MEAN" ),
        "@weight", CALCULATE ( SUM ( fact_org_measure[value] ), dim_measure[measure_group] = "Wait band" )
    )
VAR _valid = FILTER ( _perOrg, NOT ISBLANK ( [@mean] ) )
RETURN
    IF (
        COUNTROWS ( _valid ) = 1,
        MAXX ( _valid, [@mean] ),
        DIVIDE ( SUMX ( _valid, [@mean] * [@weight] ), SUMX ( FILTER ( _valid, NOT ISBLANK ( [@weight] ) ), [@weight] ) )
    )
""", "Mean days from decision to admit to admission for elective admissions during the year (ELECDUR_CALC_Mean). Not referral to treatment and not the RTT clock. For one organisation it is the published value (England 83.6). For a group of providers it is an estimate weighted by each provider's wait band counts.")
m("Median Elective Wait (Days)", F3, "0", """
VAR _level = [_Org Level]
VAR _orgs =
    CALCULATETABLE (
        VALUES ( dim_organisation[org_code] ),
        KEEPFILTERS ( FILTER ( ALL ( dim_organisation[org_level] ), ISBLANK ( _level ) || dim_organisation[org_level] = _level ) )
    )
RETURN
    IF ( COUNTROWS ( _orgs ) = 1, CALCULATE ( [_Org Value], dim_measure[measure_code] = "ELECDUR_CALC_MEDIAN" ) )
""", "Published median days from decision to admit to admission (ELECDUR_CALC_Median). England 34. Medians cannot be combined, so this is blank for groups of organisations.")
m("Mean Length of Stay (Days)", F3, "0.0", """
VAR _level = [_Org Level]
VAR _orgs =
    CALCULATETABLE (
        VALUES ( dim_organisation[org_code] ),
        KEEPFILTERS ( FILTER ( ALL ( dim_organisation[org_level] ), ISBLANK ( _level ) || dim_organisation[org_level] = _level ) )
    )
VAR _perOrg =
    ADDCOLUMNS ( _orgs,
        "@mean", CALCULATE ( SUM ( fact_org_measure[value] ), dim_measure[measure_code] = "SPELDUR_CALC_MEAN" ),
        "@weight", CALCULATE ( SUM ( fact_org_measure[value] ), dim_measure[measure_code] = "FAE_SUM" ) )
VAR _valid = FILTER ( _perOrg, NOT ISBLANK ( [@mean] ) )
RETURN
    IF ( COUNTROWS ( _valid ) = 1, MAXX ( _valid, [@mean] ),
        DIVIDE ( SUMX ( _valid, [@mean] * [@weight] ), SUMX ( FILTER ( _valid, NOT ISBLANK ( [@weight] ) ), [@weight] ) ) )
""", "Mean spell length of stay in days (SPELDUR_CALC_Mean). Published value for one organisation (England 4.7); FAE-weighted estimate for groups.")
m("Elective Admissions with Recorded Wait", F3, "#,##0", 'CALCULATE ( [_Org Value], KEEPFILTERS ( dim_measure[measure_group] = "Wait band" ) )', "Elective admissions in the year counted by wait band (sum of the eight bands, England about 6.1 million). Completed waits of patients admitted, not the waiting list. Use with dim_wait_band on an axis.")
m("Waited Under 1 Month", F3, "#,##0", org("UNDER_1MONTH_SUM"), "Elective admissions after a wait of under 1 month from decision to admit (UNDER_1MONTH_Sum).")
m("Waited 1 to 3 Months", F3, "#,##0", 'CALCULATE ( [_Org Value], dim_measure[measure_code] IN { "MONTHS1_2_SUM", "MONTHS2_3_SUM" } )', "Elective admissions after a 1 to 3 month wait (MONTHS1_2 + MONTHS2_3).")
m("Waited 3 to 6 Months", F3, "#,##0", org("MONTHS3_6_SUM"), "Elective admissions after a 3 to 6 month wait (MONTHS3_6_Sum).")
m("Waited 6 to 12 Months", F3, "#,##0", 'CALCULATE ( [_Org Value], dim_measure[measure_code] IN { "MONTHS6_9_SUM", "MONTHS9_12_SUM" } )', "Elective admissions after a 6 to 12 month wait (MONTHS6_9 + MONTHS9_12).")
m("Waited 12 to 18 Months", F3, "#,##0", org("MONTHS12_18_SUM"), "Elective admissions after a 12 to 18 month wait (MONTHS12_18_Sum).")
m("Waited 18 Months Plus", F3, "#,##0", org("MONTHS18_ABOVE_SUM"), "Elective admissions in the year after a wait of more than 18 months from decision to admit (MONTHS18_ABOVE_Sum). England 72,587. Completed waits, not the current waiting list.")
m("Long Waits 6 Months Plus", F3, "#,##0", "CALCULATE ( [_Org Value], dim_wait_band[is_long_wait_6m_plus] = TRUE () )", "Elective admissions after a wait of 6 months or more.")
m("Waited 18 Months Plus %", F3, "0.0%", "DIVIDE ( [Waited 18 Months Plus], [Elective Admissions with Recorded Wait] )", "Share of elective admissions (with a recorded wait) that waited more than 18 months.")
m("Waited 18 Months Plus % of Long Waits", F3, "0.0%", "DIVIDE ( [Waited 18 Months Plus], [Long Waits 6 Months Plus] )", "18 months plus as a share of all waits of 6 months or more.")
m("Wait Band Share %", F3, "0.0%", """
DIVIDE (
    [Elective Admissions with Recorded Wait],
    CALCULATE ( [Elective Admissions with Recorded Wait], REMOVEFILTERS ( dim_wait_band ) )
)
""", "Share of elective admissions in each wait band within the current organisation.")
m("Scenario Reduction %", F3, "0%", "SELECTEDVALUE ( 'Scenario Reduction'[Scenario Reduction], 0 ) / 100", "Selected value of the What-if slider (0 to 50%).")
m("Waited 18 Months Plus (Scenario)", F3, "#,##0", "[Waited 18 Months Plus] * ( 1 - [Scenario Reduction %] )", "Illustrative only: 18 months plus completed waits if they were reduced by the selected percentage. Not a forecast of the waiting list.")

F4 = "04 Day Case"
m("Day Case FCEs", F4, "#,##0", org("FCE_DAY"), "Day case FCEs (FCE_DAY). England 8,661,338.")
m("Day Case Rate %", F4, "0.0%", "DIVIDE ( [Day Case FCEs], [Total FCEs] )", "Day case FCEs as a share of all FCEs (England 38.4%). Includes emergencies, so it reflects case mix and must not be compared with procedure-level day surgery targets such as 80%.")
m("Procedure FCEs (National)", F4, "#,##0", 'CALCULATE ( [_Procedure Value], dim_measure[measure_code] = "FCE_SUM" )', "England FCEs by OPCS-4 main procedure (proc file). Not available by provider.")
m("Procedure Day Case FCEs (National)", F4, "#,##0", 'CALCULATE ( [_Procedure Value], dim_measure[measure_code] = "FCE_DAY_CASES" )', "England day case FCEs by OPCS-4 main procedure.")
m("Day Case Rate % by Procedure (National)", F4, "0.0%", "DIVIDE ( [Procedure Day Case FCEs (National)], [Procedure FCEs (National)] )", "Procedure-level day case rate, England only (FCE_DAY_CASES_Sum / FCE_Sum), e.g. C75 99.4%, H22 97.3%, H25 88.1%. Use with dim_opcs on the axis.")

F5 = "05 Demographics"
m("Male FCEs", F5, "#,##0", org("FCE_MALE_SUM"), "FCEs for male patients.")
m("Female FCEs", F5, "#,##0", org("FCE_FEMALE_SUM"), "FCEs for female patients.")
m("Gender Unknown FCEs", F5, "#,##0", org("FCE_UNKNOWN_GENDER_SUM"), "FCEs with gender not known or not specified.")
m("Female % of FCEs", F5, "0.0%", "DIVIDE ( [Female FCEs], [Total FCEs] )", "Female share of FCEs. Includes maternity, so not a like-for-like comparison of need.")
m("FCEs by Gender", F5, "#,##0", 'CALCULATE ( [_Org Value], KEEPFILTERS ( dim_measure[measure_group] = "Gender" ) )', "FCEs by gender; put dim_measure[measure_name] on the axis.")
m("FCEs by Age Band", F5, "#,##0", 'CALCULATE ( [_Org Value], KEEPFILTERS ( dim_measure[measure_group] = "Age band" ) )', "FCEs by age band at start of episode; use with dim_age_band on the axis.")
m("FCEs Aged 75 Plus", F5, "#,##0", 'CALCULATE ( [_Org Value], dim_age_band[life_stage] = "75+" )', "FCEs for patients aged 75 or over.")
m("FCEs Aged 75 Plus %", F5, "0.0%", "DIVIDE ( [FCEs Aged 75 Plus], [Total FCEs] )", "Share of FCEs for patients aged 75 or over (England 27.5%).")
m("FCEs Under 16", F5, "#,##0", 'CALCULATE ( [_Org Value], dim_age_band[life_stage] = "Under 16" )', "FCEs for patients aged under 16.")
m("FCEs Aged 16 to 64", F5, "#,##0", 'CALCULATE ( [_Org Value], dim_age_band[life_stage] = "16-64" )', "FCEs for patients aged 16 to 64.")
m("Ethnicity FCEs (National)", F5, "#,##0", 'CALCULATE ( [_Breakdown Value], dim_measure[measure_code] = "FCE_SUM", fact_national_breakdown[category] = "ETHNICITY" )', "England FCEs by recorded ethnic category (oth file).")
m("Ethnicity Share of FCEs %", F5, "0.0%", "DIVIDE ( [Ethnicity FCEs (National)], CALCULATE ( [Ethnicity FCEs (National)], REMOVEFILTERS ( dim_ethnicity ) ) )", "Share of England FCEs by ethnic group.")
m("Ethnicity Not Stated Rate %", F5, "0.0%", "DIVIDE ( CALCULATE ( [Ethnicity FCEs (National)], dim_ethnicity[is_not_stated] = TRUE () ), CALCULATE ( [Ethnicity FCEs (National)], REMOVEFILTERS ( dim_ethnicity ) ) )", "FCEs with ethnicity Not stated or Not known (England 13.0%). A data quality risk for equity analysis such as Core20PLUS5.")

F6 = "06 Deprivation and Equity"
imd = 'fact_national_breakdown[category] = "IMD_DECILE"'
m("IMD FCEs", F6, "#,##0", f'CALCULATE ( [_Breakdown Value], dim_measure[measure_code] = "FCE_SUM", {imd} )', "England FCEs by IMD decile of residence (oth file).")
m("IMD Emergency Admissions", F6, "#,##0", f'CALCULATE ( [_Breakdown Value], dim_measure[measure_code] = "FAE_EMERGENCY_SUM", {imd} )', "England emergency FAEs by IMD decile.")
m("IMD Bed Days", F6, "#,##0", f'CALCULATE ( [_Breakdown Value], dim_measure[measure_code] = "FCE_BED_DAYS", {imd} )', "England bed days by IMD decile.")
m("IMD FAEs", F6, "#,##0", f'CALCULATE ( [_Breakdown Value], dim_measure[measure_code] = "FAE_SUM", {imd} )', "England FAEs by IMD decile.")
m("IMD Emergency Rate %", F6, "0.0%", "DIVIDE ( [IMD Emergency Admissions], [IMD FAEs] )", "Emergency FAEs as a share of FAEs within each IMD decile.")
m("Most Deprived Emergency Admissions", F6, "#,##0", "CALCULATE ( [IMD Emergency Admissions], dim_imd_decile[decile_number] = 1 )", "Emergency FAEs, most deprived 10% (832,523).")
m("Least Deprived Emergency Admissions", F6, "#,##0", "CALCULATE ( [IMD Emergency Admissions], dim_imd_decile[decile_number] = 10 )", "Emergency FAEs, least deprived 10% (521,340).")
m("Deprivation Emergency Ratio", F6, "0.00", "DIVIDE ( [Most Deprived Emergency Admissions], [Least Deprived Emergency Admissions] )", "Emergency admissions, most deprived decile divided by least deprived (832,523 / 521,340 = 1.60). Crude counts, not age-standardised. Deciles have roughly equal populations, so this is a fair crude comparison; it does not show cause.")
m("Deprivation Emergency Gap", F6, "#,##0", "[Most Deprived Emergency Admissions] - [Least Deprived Emergency Admissions]", "Absolute difference in emergency FAEs between the most and least deprived deciles.")
m("Most Deprived FCEs", F6, "#,##0", "CALCULATE ( [IMD FCEs], dim_imd_decile[decile_number] = 1 )", "FCEs, most deprived 10%.")
m("Least Deprived FCEs", F6, "#,##0", "CALCULATE ( [IMD FCEs], dim_imd_decile[decile_number] = 10 )", "FCEs, least deprived 10%.")
m("Most Deprived Bed Days", F6, "#,##0", "CALCULATE ( [IMD Bed Days], dim_imd_decile[decile_number] = 1 )", "Bed days, most deprived 10%.")
m("Least Deprived Bed Days", F6, "#,##0", "CALCULATE ( [IMD Bed Days], dim_imd_decile[decile_number] = 10 )", "Bed days, least deprived 10%.")
m("Deprivation FCE Uplift %", F6, "0.0%", "DIVIDE ( [Most Deprived FCEs], [Least Deprived FCEs] ) - 1", "How many more FCEs the most deprived decile has than the least deprived (crude).")
m("Deprivation Bed Day Uplift %", F6, "0.0%", "DIVIDE ( [Most Deprived Bed Days], [Least Deprived Bed Days] ) - 1", "How many more bed days the most deprived decile uses than the least deprived (crude).")

F7 = "07 Clinical"
m("Admissions by Diagnosis Chapter", F7, "#,##0", 'CALCULATE ( [_Org Value], KEEPFILTERS ( dim_measure[measure_group] = "Diagnosis chapter" ) )', "FAEs by ICD-10 chapter of primary diagnosis (planning file). Use with dim_diagnosis_chapter on the axis.")
for nm, code, txt in [("Cancer Admissions (C00-D48)", "C00_D48", "Neoplasms"), ("Digestive Admissions (K00-K93)", "K00_K93", "Diseases of the digestive system"),
                      ("Respiratory Admissions (J00-J99)", "J00_J99", "Diseases of the respiratory system"), ("Circulatory Admissions (I00-I99)", "I00_I99", "Diseases of the circulatory system"),
                      ("Musculoskeletal Admissions (M00-M99)", "M00_M99", "Musculoskeletal and connective tissue"), ("Maternity Admissions (O00-O99)", "O00_O99", "Pregnancy, childbirth and the puerperium")]:
    m(nm, F7, "#,##0", org(code), f"FAEs with a primary diagnosis in ICD-10 {code.replace('_', '-')}: {txt}.")
m("Mental Health Admissions (F00-F99)", F7, "#,##0", org("F00_F99"), "FAEs with a primary diagnosis of mental and behavioural disorders. HES Admitted Patient Care excludes most mental health inpatient activity, which is reported in the Mental Health Services Data Set, so this understates mental health demand.")
m("FCEs by Procedure Group", F7, "#,##0", 'CALCULATE ( [_Org Value], KEEPFILTERS ( dim_measure[measure_group] = "Procedure group" ) )', "FCEs by OPCS-4 chapter of main procedure (planning file, available by provider).")
m("No Procedure FCEs", F7, "#,##0", org("NO_PROCEDURE_SUM"), "FCEs with no procedure recorded, largely medical admissions.")
m("No Procedure % of FCEs", F7, "0.0%", "DIVIDE ( [No Procedure FCEs], [Total FCEs] )", "Share of FCEs with no procedure recorded.")
m("Specialty FCEs (National)", F7, "#,##0", 'CALCULATE ( [_Breakdown Value], dim_measure[measure_code] = "FCE_SUM", fact_national_breakdown[category] = "MAINSPEF" )', "England FCEs by main specialty of consultant (oth file).")
m("Specialty FCEs by Age Band (National)", F7, "#,##0", 'CALCULATE ( [_Breakdown Value], fact_national_breakdown[category] = "MAINSPEF", KEEPFILTERS ( dim_measure[measure_group] = "Age band" ) )', "England FCEs by main specialty and age band, for the specialty x age heatmap.")
m("Specialty Mean Length of Stay (National)", F7, "0.0", 'IF ( HASONEVALUE ( dim_specialty[specialty_code] ), CALCULATE ( [_Breakdown Value], dim_measure[measure_code] = "SPELDUR_CALC_MEAN", fact_national_breakdown[category] = "MAINSPEF" ) )', "Published mean length of stay for one main specialty, England.")
m("Specialty Emergency Rate % (National)", F7, "0.0%", 'DIVIDE ( CALCULATE ( [_Breakdown Value], dim_measure[measure_code] = "FAE_EMERGENCY_SUM", fact_national_breakdown[category] = "MAINSPEF" ), CALCULATE ( [_Breakdown Value], dim_measure[measure_code] = "FAE_SUM", fact_national_breakdown[category] = "MAINSPEF" ) )', "Emergency FAEs as a share of FAEs for a main specialty, England.")
m("Diagnosis FCEs (National)", F7, "#,##0", 'CALCULATE ( [_Diagnosis Value], dim_measure[measure_code] = "FCE_SUM" )', "England FCEs by ICD-10 primary diagnosis code (diag file). Filter dim_icd10[code_level] to avoid adding 3- and 4-character rows together.")
m("Admissions by External Cause", F7, "#,##0", 'CALCULATE ( [_Org Value], KEEPFILTERS ( dim_measure[measure_group] = "External cause" ) )', "FAEs by first external cause group.")

F8 = "08 Provider Benchmarking"
m("Share of England 18m+ Waits", F8, "0.0%", "DIVIDE ( [Waited 18 Months Plus], CALCULATE ( [Waited 18 Months Plus], REMOVEFILTERS ( dim_organisation ) ) )", "Share of England's 18 months plus completed waits. RH8 Royal Devon: 27,640 of 72,587 (38%), which needs a data quality check before it is read as performance.")
m("Share of Region 18m+ Waits", F8, "0.0%", """
VAR _region = SELECTEDVALUE ( dim_organisation[region_code] )
RETURN
    IF (
        NOT ISBLANK ( _region ) && NOT ( _region IN { "UNMAPPED", "ENGLAND" } ),
        DIVIDE (
            [Waited 18 Months Plus],
            CALCULATE ( [Waited 18 Months Plus], REMOVEFILTERS ( dim_organisation ), dim_organisation[org_code] = _region )
        )
    )
""", "A provider's share of its region's published 18 months plus waits (RH8: 88% of the South West's 31,415).")
m("Region Mean Wait excl. Selected Provider", F8, "0.0", """
VAR _org = SELECTEDVALUE ( dim_organisation[org_code] )
VAR _region = SELECTEDVALUE ( dim_organisation[region_code] )
VAR _providerMean = [Mean Elective Wait (Days)]
VAR _providerWeight = [Elective Admissions with Recorded Wait]
VAR _regionMean = CALCULATE ( [Mean Elective Wait (Days)], REMOVEFILTERS ( dim_organisation ), dim_organisation[org_code] = _region )
VAR _regionWeight = CALCULATE ( [Elective Admissions with Recorded Wait], REMOVEFILTERS ( dim_organisation ), dim_organisation[org_code] = _region )
RETURN
    IF (
        NOT ISBLANK ( _org ) && NOT ( _region IN { "UNMAPPED", "ENGLAND" } ) && _org <> _region,
        DIVIDE ( _regionMean * _regionWeight - _providerMean * _providerWeight, _regionWeight - _providerWeight )
    )
""", "Estimated mean elective wait for the selected provider's region with that provider removed, weighted by wait band counts. South West excluding RH8 is about 80 days against 125.8 including it. An estimate, because published means and band counts are rounded.")
m("Provider Mean Wait Upper Fence (Days)", F8, "0.0", """
VAR _values =
    CALCULATETABLE (
        ADDCOLUMNS (
            VALUES ( fact_org_measure[org_code] ),
            "@mean", CALCULATE ( SUM ( fact_org_measure[value] ), dim_measure[measure_code] = "ELECDUR_CALC_MEAN" ),
            "@waits", CALCULATE ( SUM ( fact_org_measure[value] ), dim_measure[measure_group] = "Wait band" )
        ),
        REMOVEFILTERS ( dim_organisation ),
        dim_organisation[org_level] = "PROVIDER"
    )
VAR _eligible = FILTER ( _values, NOT ISBLANK ( [@mean] ) && [@waits] >= 100 )
VAR _q1 = PERCENTILEX.INC ( _eligible, [@mean], 0.25 )
VAR _q3 = PERCENTILEX.INC ( _eligible, [@mean], 0.75 )
RETURN
    _q3 + 1.5 * ( _q3 - _q1 )
""", "Upper IQR fence (Q3 + 1.5 x IQR) of provider mean elective waits, across providers with at least 100 recorded elective waits.")
m("Provider Mean Wait Outlier Flag", F8, "0", """
VAR _mean = [Mean Elective Wait (Days)]
VAR _waits = [Elective Admissions with Recorded Wait]
RETURN
    IF (
        HASONEVALUE ( dim_organisation[org_code] ) && NOT ISBLANK ( _mean ),
        IF ( _waits >= 100 && _mean > [Provider Mean Wait Upper Fence (Days)], 1, 0 )
    )
""", "1 when a provider's mean elective wait is above the upper IQR fence and it has at least 100 recorded waits; 0 otherwise. Flags a provider for a data quality and operational check, not a judgement.")
m("Provider Outlier Count", F8, "#,##0", """
SUMX (
    CALCULATETABLE ( VALUES ( dim_organisation[org_code] ), dim_organisation[org_level] = "PROVIDER" ),
    [Provider Mean Wait Outlier Flag]
)
""", "Number of providers flagged as mean wait outliers in the current filter.")
m("Provider Highlight Colour", F8, None, """
VAR _code = SELECTEDVALUE ( dim_organisation[org_code] )
RETURN
    SWITCH (
        TRUE (),
        [Provider Mean Wait Outlier Flag] = 1, "#DA291C",
        _code = "Z9G5F", "#FFB81C",
        SELECTEDVALUE ( dim_organisation[provider_group] ) = "CHEC", "#00A499",
        "#005EB8"
    )
""", "Conditional formatting colour: red for mean wait outliers, warm yellow for CHEC Preston, aqua for other CHEC sites, NHS blue otherwise.")
m("Provider Rank by 18m+ Waits", F8, "#,##0", """
VAR _mine = [Waited 18 Months Plus]
VAR _all =
    CALCULATETABLE (
        ADDCOLUMNS ( VALUES ( dim_organisation[org_code] ), "@v", [Waited 18 Months Plus] ),
        REMOVEFILTERS ( dim_organisation ),
        dim_organisation[org_level] = "PROVIDER"
    )
RETURN
    IF ( HASONEVALUE ( dim_organisation[org_code] ) && NOT ISBLANK ( _mine ), COUNTROWS ( FILTER ( _all, [@v] > _mine ) ) + 1 )
""", "Rank of a provider among all providers by 18 months plus completed waits (1 = most).")
m("Eye Procedure FCEs", F8, "#,##0", org("EYE_SUM"), "FCEs with a main procedure in OPCS-4 chapter C (Eye), from the planning file so available by provider.")
m("Eye Procedure Share of FCEs %", F8, "0.0%", "DIVIDE ( [Eye Procedure FCEs], [Total FCEs] )", "Eye procedure FCEs as a share of all FCEs: how specialised a provider is in eye surgery.")
m("Share of England Eye Procedure FCEs %", F8, "0.0%", "DIVIDE ( [Eye Procedure FCEs], CALCULATE ( [Eye Procedure FCEs], REMOVEFILTERS ( dim_organisation ) ) )", "Share of England's eye procedure FCEs.")
m("Eye Procedure FCEs per Site", F8, "#,##0", "DIVIDE ( [Eye Procedure FCEs], [Provider Count] )", "Average eye procedure FCEs per provider site in the group.")
m("Sites", F8, "#,##0", """
COUNTROWS (
    CALCULATETABLE ( VALUES ( dim_organisation[org_code] ), dim_organisation[org_level] = "PROVIDER" )
)
""", "Provider sites in the current filter.")

F9 = "09 Data Quality"
m("Planning Rows", F9, "#,##0", "COUNTROWS ( fact_org_measure )", "Rows loaded from the planning file in the current filter.")
m("Suppressed Values", F9, "#,##0", "CALCULATE ( COUNTROWS ( fact_org_measure ), fact_org_measure[is_suppressed] = TRUE () )", "Planning-file values suppressed by NHS England ('*'). 5,231 of 66,323 rows.")
m("Suppression Rate %", F9, "0.0%", "DIVIDE ( [Suppressed Values], [Planning Rows] )", "Share of planning-file values suppressed (7.9% overall).")
m("Breakdown Suppression Rate %", F9, "0.0%", "DIVIDE ( CALCULATE ( COUNTROWS ( fact_national_breakdown ), fact_national_breakdown[is_suppressed] = TRUE () ), COUNTROWS ( fact_national_breakdown ) )", "Share of oth-file values suppressed.")
m("Procedure Suppression Rate %", F9, "0.0%", "DIVIDE ( CALCULATE ( COUNTROWS ( fact_procedure ), fact_procedure[is_suppressed] = TRUE () ), COUNTROWS ( fact_procedure ) )", "Share of proc-file values suppressed.")
m("Diagnosis Suppression Rate %", F9, "0.0%", "DIVIDE ( CALCULATE ( COUNTROWS ( fact_diagnosis ), fact_diagnosis[is_suppressed] = TRUE () ), COUNTROWS ( fact_diagnosis ) )", "Share of diag-file values suppressed.")
m("Unmapped Provider Count", F9, "#,##0", 'CALCULATE ( COUNTROWS ( dim_organisation ), dim_organisation[org_level] = "PROVIDER", dim_organisation[region_code] = "UNMAPPED" )', "Providers with no NHS ODS region match (mostly independent sector sites, plus a few NHS bodies not in the ODS trust list).")
m("Unmapped NHS Provider Count", F9, "#,##0", 'CALCULATE ( COUNTROWS ( dim_organisation ), dim_organisation[org_level] = "PROVIDER", dim_organisation[region_code] = "UNMAPPED", dim_organisation[is_independent_sector] = FALSE () )', "3-character NHS provider codes with no ODS region match.")
m("Provider Table Value", F9, "#,##0", "SUM ( fact_provider_table[value] )", "Value from the presentation provider table, for reconciliation with the planning file.")
m("Provider Table Difference", F9, "#,##0.0", "[Provider Table Value] - [_Planning Value Raw]", "Provider table minus planning file for the same organisation and measure. Mean and median waits differ by rounding.")
m("Gender Recorded %", F9, "0.0%", "1 - DIVIDE ( [Gender Unknown FCEs], [Total FCEs] )", "Share of FCEs with a known gender.")
m("Age Recorded %", F9, "0.0%", "DIVIDE ( [FCEs by Age Band], [Total FCEs] )", "Age band FCEs as a share of all FCEs.")
m("IMD Recorded %", F9, "0.0%", "DIVIDE ( CALCULATE ( [IMD FCEs], REMOVEFILTERS ( dim_imd_decile ) ), CALCULATE ( [Total FCEs], REMOVEFILTERS ( dim_organisation ) ) )", "FCEs with an IMD decile (an English residence) as a share of England FCEs.")
m("Ethnicity Recorded %", F9, "0.0%", "1 - [Ethnicity Not Stated Rate %]", "FCEs with a stated ethnic category.")
m("Procedure Recorded %", F9, "0.0%", "1 - [No Procedure % of FCEs]", "Share of FCEs with a procedure. Low values are expected for medical admissions, so this is case mix as much as completeness.")
m("DQ Actual", F9, "#,0.##", """
VAR _id = SELECTEDVALUE ( dq_control_total[check_id] )
RETURN
    SWITCH (
        _id,
        1, CALCULATE ( [Total FCEs], REMOVEFILTERS ( dim_organisation ) ),
        2, CALCULATE ( [Total FAEs], REMOVEFILTERS ( dim_organisation ) ),
        3, CALCULATE ( [Day Case FCEs], REMOVEFILTERS ( dim_organisation ) ),
        4, CALCULATE ( [Emergency Admissions], REMOVEFILTERS ( dim_organisation ) ),
        5, CALCULATE ( [Waiting List Admissions], REMOVEFILTERS ( dim_organisation ) ),
        6, CALCULATE ( [Planned Admissions], REMOVEFILTERS ( dim_organisation ) ),
        7, ROUND ( CALCULATE ( [Mean Elective Wait (Days)], REMOVEFILTERS ( dim_organisation ) ), 1 ),
        8, CALCULATE ( [Median Elective Wait (Days)], REMOVEFILTERS ( dim_organisation ) ),
        9, CALCULATE ( [Waited 18 Months Plus], REMOVEFILTERS ( dim_organisation ) ),
        10, CALCULATE ( [Waited 18 Months Plus], REMOVEFILTERS ( dim_organisation ), dim_organisation[org_code] = "Y58" ),
        11, CALCULATE ( [Waited 18 Months Plus], REMOVEFILTERS ( dim_organisation ), dim_organisation[org_code] = "RH8" ),
        12, [Most Deprived Emergency Admissions],
        13, [Least Deprived Emergency Admissions],
        14, ROUND ( [Deprivation Emergency Ratio], 2 ),
        15, ROUND ( CALCULATE ( [Waiting List to Planned Admission Ratio], REMOVEFILTERS ( dim_organisation ) ), 2 ),
        16, CALCULATE ( [_Planning Value Raw], REMOVEFILTERS ( dim_organisation ), dim_organisation[org_level] = "PROVIDER", dim_measure[measure_code] = "FCE_SUM" ),
        17, CALCULATE ( [_Planning Value Raw], REMOVEFILTERS ( dim_organisation ), dim_organisation[org_level] = "PROVIDER", dim_measure[measure_code] = "MONTHS18_ABOVE_SUM" ),
        18, CALCULATE ( [Elective Admissions with Recorded Wait], REMOVEFILTERS ( dim_organisation ) ),
        19, CALCULATE ( [Provider Table Value], REMOVEFILTERS ( dim_organisation ), dim_organisation[org_code] = "ENGLAND", dim_measure[measure_code] = "FCE_SUM" ),
        20, CALCULATE ( [Diagnosis FCEs (National)], dim_icd10[code_level] = "3-character" ),
        21, CALCULATE ( [Procedure FCEs (National)], dim_opcs[code_level] = "3-character" ),
        22, CALCULATE ( COUNTROWS ( fact_org_measure ), REMOVEFILTERS ( dim_organisation ) ),
        23, COUNTROWS ( fact_national_breakdown ),
        24, COUNTROWS ( fact_procedure ),
        25, COUNTROWS ( fact_diagnosis ),
        26, CALCULATE ( [Suppressed Values], REMOVEFILTERS ( dim_organisation ) )
    )
""", "Actual value of the selected data quality check, computed from the model. Organisation filters are removed so checks always run against the full data (under RLS, organisation checks show what the user can see).")
m("DQ Expected", F9, "#,0.##", "SELECTEDVALUE ( dq_control_total[expected_value] )", "Expected value of the selected check.")
m("DQ Difference", F9, "#,##0.00", "IF ( HASONEVALUE ( dq_control_total[check_id] ), [DQ Actual] - [DQ Expected] )", "Actual minus expected.")
m("DQ Difference %", F9, "0.00%", "IF ( HASONEVALUE ( dq_control_total[check_id] ), DIVIDE ( [DQ Actual] - [DQ Expected], [DQ Expected] ) )", "Relative difference.")
m("DQ Status", F9, None, """
VAR _actual = [DQ Actual]
VAR _expected = [DQ Expected]
VAR _tolerance = SELECTEDVALUE ( dq_control_total[tolerance_pct], 0 )
RETURN
    IF (
        HASONEVALUE ( dq_control_total[check_id] ),
        IF ( NOT ISBLANK ( _actual ) && ABS ( _actual - _expected ) <= ABS ( _expected ) * _tolerance + 1E-9, "PASS", "FAIL" )
    )
""", "PASS when the actual value is within tolerance of the expected value (exact for control totals, 0.5% for sums of rounded provider values).")
m("DQ Status Colour", F9, None, 'SWITCH ( [DQ Status], "PASS", "#007F3B", "FAIL", "#DA291C" )', "Conditional formatting colour for DQ Status (NHS green / emergency red).")
m("DQ Checks Passed", F9, "#,##0", 'COUNTROWS ( FILTER ( VALUES ( dq_control_total[check_id] ), [DQ Status] = "PASS" ) )', "Number of data quality checks passing.")
m("DQ Checks Total", F9, "#,##0", "COUNTROWS ( VALUES ( dq_control_total[check_id] ) )", "Number of data quality checks.")
m("DQ Checks Summary", F9, None, '[DQ Checks Passed] & " of " & [DQ Checks Total] & " checks pass"', "Text summary for the Data Quality page and Home footer.")

# Report text helpers
m("Report Title Note", H, None, '"Source: NHS England, Hospital Episode Statistics, Admitted Patient Care 2024-25 (Open Government Licence v3.0). Published aggregates; values of 1 to 5 suppressed as *."', "Source footnote text.", True)
m("Selected Organisation", H, None, """
VAR _n = SELECTEDVALUE ( dim_organisation[org_label] )
RETURN IF ( ISBLANK ( _n ), "England", _n )
""", "Name of the selected organisation, for dynamic titles.", True)


# ----------------------------------------------------------------------------
# Writers
# ----------------------------------------------------------------------------
def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def col_tmdl(table: str, col: dict) -> str:
    out = desc(col["description"], 1)
    out += f"{T}column {q(col['name'])}\n"
    out += f"{T * 2}dataType: {col['dtype']}\n"
    if col.get("fmt"):
        out += f"{T * 2}formatString: {col['fmt']}\n"
    elif col["dtype"] == "int64":
        out += f"{T * 2}formatString: 0\n"
    elif col["dtype"] == "double":
        out += f"{T * 2}formatString: #,##0.00\n"
    if col["hidden"]:
        out += f"{T * 2}isHidden\n"
    out += f"{T * 2}lineageTag: {tag(table, col['name'])}\n"
    summ = col.get("summarize") or "none"
    out += f"{T * 2}summarizeBy: {summ}\n"
    out += f"{T * 2}sourceColumn: {col['name']}\n"
    if col.get("sort"):
        out += f"{T * 2}sortByColumn: {q(col['sort'])}\n"
    out += f"\n{T * 2}annotation SummarizationSetBy = User\n\n"
    return out


def table_tmdl(t: dict) -> str:
    name = t["name"]
    out = desc(t["description"], 0)
    out += f"table {q(name)}\n"
    if t.get("hidden"):
        out += f"{T}isHidden\n"
    out += f"{T}lineageTag: {tag(name)}\n\n"
    if name == "_Measures":
        for ms in MEASURES:
            out += measure_tmdl(ms)
    for col in t["columns"]:
        out += col_tmdl(name, col)
    out += f"{T}partition {q(name)} = m\n{T * 2}mode: import\n{T * 2}source =\n"
    out += block(PQ[name], 4)
    out += f"\n{T}annotation PBI_ResultType = Table\n"
    return out


def measure_tmdl(ms: dict) -> str:
    out = desc(ms["description"], 1)
    expr = ms["expr"].strip("\n")
    if "\n" in expr:
        out += f"{T}measure {q(ms['name'])} =\n" + block(expr, 3)
    else:
        out += f"{T}measure {q(ms['name'])} = {expr}\n"
    if ms["fmt"]:
        out += f"{T * 2}formatString: {ms['fmt']}\n"
    if ms["hidden"]:
        out += f"{T * 2}isHidden\n"
    out += f"{T * 2}displayFolder: {ms['folder']}\n"
    out += f"{T * 2}lineageTag: {tag('_Measures', ms['name'])}\n\n"
    return out


def field_parameter(name: str, rows: list[tuple[str, str]], description: str) -> str:
    vals = ",\n".join(f'    ("{label}", NAMEOF ( \'_Measures\'[{meas}] ), {i})' for i, (label, meas) in enumerate(rows))
    out = desc(description, 0)
    out += f"table {q(name)}\n{T}lineageTag: {tag(name)}\n\n"
    out += f"{T}column {q(name)}\n{T * 2}dataType: string\n{T * 2}lineageTag: {tag(name, 'label')}\n{T * 2}summarizeBy: none\n"
    out += f"{T * 2}sourceColumn: [Value1]\n{T * 2}sortByColumn: {q(name + ' Order')}\n\n"
    out += f"{T * 2}relatedColumnDetails\n{T * 3}groupByColumn: {q(name + ' Fields')}\n\n"
    out += f"{T * 2}annotation SummarizationSetBy = Automatic\n\n"
    out += f"{T}column {q(name + ' Fields')}\n{T * 2}dataType: string\n{T * 2}isHidden\n{T * 2}lineageTag: {tag(name, 'fields')}\n"
    out += f"{T * 2}summarizeBy: none\n{T * 2}sourceColumn: [Value2]\n{T * 2}sortByColumn: {q(name + ' Order')}\n\n"
    out += f"{T * 2}extendedProperty ParameterMetadata =\n{T * 4}{{\n{T * 4}  \"version\": 3,\n{T * 4}  \"kind\": 2\n{T * 4}}}\n\n"
    out += f"{T * 2}annotation SummarizationSetBy = Automatic\n\n"
    out += f"{T}column {q(name + ' Order')}\n{T * 2}dataType: int64\n{T * 2}isHidden\n{T * 2}formatString: 0\n{T * 2}lineageTag: {tag(name, 'order')}\n"
    out += f"{T * 2}summarizeBy: sum\n{T * 2}sourceColumn: [Value3]\n\n{T * 2}annotation SummarizationSetBy = Automatic\n\n"
    out += f"{T}partition {q(name)} = calculated\n{T * 2}mode: import\n{T * 2}source =\n"
    out += block("{\n" + vals + "\n}", 4)
    out += f"\n{T}annotation PBI_Id = {tag(name, 'id').replace('-', '')}\n"
    return out


def whatif_table() -> str:
    name = "Scenario Reduction"
    out = desc("What-if parameter for the Elective Long Waits page: illustrative percentage reduction in 18 months plus waits (0 to 50%).", 0)
    out += f"table {q(name)}\n{T}lineageTag: {tag(name)}\n\n"
    out += f"{T}column {q(name)}\n{T * 2}dataType: int64\n{T * 2}formatString: 0\n{T * 2}lineageTag: {tag(name, 'col')}\n"
    out += f"{T * 2}summarizeBy: none\n{T * 2}sourceColumn: [Value]\n\n{T * 2}annotation SummarizationSetBy = User\n\n"
    out += f"{T}partition {q(name)} = calculated\n{T * 2}mode: import\n{T * 2}source = GENERATESERIES ( 0, 50, 5 )\n\n"
    out += f"{T}annotation PBI_Id = {tag(name, 'id').replace('-', '')}\n"
    return out


RELATIONSHIPS = [
    ("fact_org_measure", "org_code", "dim_organisation", "org_code"),
    ("fact_org_measure", "measure_code", "dim_measure", "measure_code"),
    ("fact_org_measure", "measure_code", "dim_wait_band", "measure_code"),
    ("fact_org_measure", "measure_code", "dim_age_band", "measure_code"),
    ("fact_org_measure", "measure_code", "dim_procedure_group", "measure_code"),
    ("fact_org_measure", "measure_code", "dim_diagnosis_chapter", "measure_code"),
    ("fact_org_measure", "measure_code", "dim_external_cause", "measure_code"),
    ("fact_org_measure", "measure_code", "dim_specialty", "specialty_code"),
    ("fact_national_breakdown", "measure_code", "dim_measure", "measure_code"),
    ("fact_national_breakdown", "measure_code", "dim_age_band", "measure_code"),
    ("fact_national_breakdown", "breakdown_key", "dim_imd_decile", "breakdown_key"),
    ("fact_national_breakdown", "breakdown_key", "dim_ethnicity", "breakdown_key"),
    ("fact_national_breakdown", "breakdown_key", "dim_specialty", "breakdown_key"),
    ("fact_procedure", "measure_code", "dim_measure", "measure_code"),
    ("fact_procedure", "opcs_key", "dim_opcs", "opcs_key"),
    ("fact_diagnosis", "measure_code", "dim_measure", "measure_code"),
    ("fact_diagnosis", "icd10_key", "dim_icd10", "icd10_key"),
    ("fact_provider_table", "org_code", "dim_organisation", "org_code"),
    ("fact_provider_table", "measure_code", "dim_measure", "measure_code"),
]

RLS = """
role 'Region Manager'
	modelPermission: read

	tablePermission dim_organisation =
			VAR _regions =
			    CALCULATETABLE ( VALUES ( security_user_region[region_name] ), security_user_region[user_principal_name] = USERPRINCIPALNAME () )
			RETURN
			    [region_name] IN _regions

	tablePermission security_user_region = [user_principal_name] = USERPRINCIPALNAME ()

"""


if PUBLIC:
    TABLES = [t for t in TABLES if t["name"] != "security_user_region"]


def main():
    if DEF.exists():
        shutil.rmtree(DEF)
    write(SM / "definition.pbism", json.dumps({"version": "4.2", "settings": {}}, indent=2) + "\n")
    write(DEF / "database.tmdl", "database\n\tcompatibilityLevel: 1601\n\n")
    names = [t["name"] for t in TABLES] + ["Regional Metric", "Deprivation Metric", "Scenario Reduction"]
    model = ("model Model\n\tculture: en-GB\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tdiscourageImplicitMeasures\n"
             "\tsourceQueryCulture: en-GB\n\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n"
             f"annotation PBI_QueryOrder = {json.dumps(list(EXPRESSIONS) + [t['name'] for t in TABLES])}\n\n"
             "annotation __PBI_TimeIntelligenceEnabled = 0\n\n")
    model += "".join(f"ref table {q(n)}\n" for n in names)
    if not PUBLIC:
        model += "\nref role 'Region Manager'\n"
    write(DEF / "model.tmdl", model)
    exprs = ""
    for name, e in EXPRESSIONS.items():
        exprs += desc(e["description"], 0)
        v = e["value"].strip("\n")
        if "\n" in v:
            exprs += f"expression {name} =\n" + block(v, 2)
        else:
            exprs += f"expression {name} = {v}\n"
        exprs += f"\tlineageTag: {tag('expr', name)}\n\n\tannotation PBI_ResultType = {e['result']}\n\n"
    write(DEF / "expressions.tmdl", exprs)
    for t in TABLES:
        write(DEF / "tables" / f"{t['name']}.tmdl", table_tmdl(t))
    write(DEF / "tables" / "Regional Metric.tmdl", field_parameter("Regional Metric", [
        ("FCEs", "Total FCEs"), ("Mean elective wait (days)", "Mean Elective Wait (Days)"),
        ("Waited 18 months plus", "Waited 18 Months Plus"), ("Emergency rate %", "Emergency Rate %"),
        ("Day case rate %", "Day Case Rate %")],
        "Field parameter for the Regional Benchmarking page: switches the regional chart between activity, waits and admission mix."))
    write(DEF / "tables" / "Deprivation Metric.tmdl", field_parameter("Deprivation Metric", [
        ("Emergency admissions", "IMD Emergency Admissions"), ("Bed days", "IMD Bed Days"), ("FCEs", "IMD FCEs"),
        ("Emergency rate %", "IMD Emergency Rate %")],
        "Field parameter for the Deprivation page: switches the IMD gradient between emergency admissions, bed days, FCEs and emergency rate."))
    write(DEF / "tables" / "Scenario Reduction.tmdl", whatif_table())
    rel = ""
    for f, fc, t, tc in RELATIONSHIPS:
        rel += f"relationship {tag('rel', f, fc, t)}\n\tfromColumn: {q(f)}.{q(fc)}\n\ttoColumn: {q(t)}.{q(tc)}\n\n"
    write(DEF / "relationships.tmdl", rel)
    if not PUBLIC:
        write(DEF / "roles" / "Region Manager.tmdl", RLS.lstrip("\n"))
    print(f"tables {len(names)}, measures {len(MEASURES)} ({sum(not x['hidden'] for x in MEASURES)} visible), relationships {len(RELATIONSHIPS)}")


if __name__ == "__main__":
    main()
