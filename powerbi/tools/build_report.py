"""Generate the PBIR report (11 pages + drill-through) for NHS HES Inpatient Analytics.

Run:  python powerbi/tools/build_report.py
Writes powerbi/NHS_HES_Inpatient.Report/ and the .pbip. Scaffolds the report as code;
after the first open in Power BI Desktop the PBIR folder is the source of truth.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# --public builds the same report bound to the public model (no RLS), for Publish to web.
PUBLIC = "--public" in __import__("sys").argv
NAME = "NHS_HES_Inpatient_Public" if PUBLIC else "NHS_HES_Inpatient"
RPT = ROOT / f"{NAME}.Report"
DEF = RPT / "definition"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
V_VISUAL, V_PAGE, V_REPORT = "2.10.0", "2.1.0", "3.1.0"

NHS_BLUE, DARK_BLUE, BRIGHT_BLUE, LIGHT_BLUE = "#005EB8", "#003087", "#0072CE", "#41B6E6"
AQUA, YELLOW, RED, DARK_GREY, PALE_GREY, WHITE, TEXT = "#00A499", "#FFB81C", "#DA291C", "#425563", "#E8EDEE", "#FFFFFF", "#212B32"
W, H = 1280, 720


# ----------------------------------------------------------------------------
# Expression helpers
# ----------------------------------------------------------------------------
def lit(v):
    if isinstance(v, bool):
        s = "true" if v else "false"
    elif isinstance(v, int):
        s = f"{v}L"
    elif isinstance(v, float):
        s = f"{v}D"
    else:
        s = "'" + str(v).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": s}}}


def num(v):
    return {"expr": {"Literal": {"Value": f"{v}D"}}}


def color(hex_):
    return {"solid": {"color": lit(hex_)}}


def M(name):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": name}}


def C(table, col):
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": col}}


def ref(field):
    k = "Measure" if "Measure" in field else "Column"
    return f'{field[k]["Expression"]["SourceRef"]["Entity"]}.{field[k]["Property"]}'


def proj(field, display=None):
    p = {"field": field, "queryRef": ref(field), "nativeQueryRef": field[next(iter(field))]["Property"]}
    if display:
        p["displayName"] = display
    return p


def measure_color(name):
    return {"solid": {"color": {"expr": M(name)}}}


_filter_counter = [0]


def cat_filter(table, col, values, negate=False, hidden=True):
    _filter_counter[0] += 1
    vals = [[{"Literal": {"Value": (("true" if v else "false") if isinstance(v, bool) else "'" + str(v).replace("'", "''") + "'")}}] for v in values]
    cond = {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": col}}], "Values": vals}}
    if negate:
        cond = {"Not": {"Expression": cond}}
    return {
        "name": f"f{_filter_counter[0]:03d}",
        "field": C(table, col),
        "type": "Categorical",
        "filter": {"Version": 2, "From": [{"Name": "t", "Entity": table, "Type": 0}], "Where": [{"Condition": cond}]},
        "howCreated": "User",
        "isHiddenInViewMode": hidden,
    }


REGIONS_ONLY = [lambda: cat_filter("dim_organisation", "org_level", ["REGION"]),
                lambda: cat_filter("dim_organisation", "is_wales", [True], negate=True)]


# ----------------------------------------------------------------------------
# Visual builders
# ----------------------------------------------------------------------------
class Page:
    def __init__(self, name, display, title, subtitle, hidden=False):
        self.name, self.display, self.title, self.subtitle, self.hidden = name, display, title, subtitle, hidden
        self.visuals, self.filters, self.binding = [], [], None
        self.n = 0

    def add(self, visual: dict, x, y, w, h, filters=None, title=None, alt=None, container=None):
        self.n += 1
        v = {
            "$schema": f"{SCHEMA}/visualContainer/{V_VISUAL}/schema.json",
            "name": f"{self.name}_v{self.n:02d}",
            "position": {"x": x, "y": y, "z": self.n * 100, "width": w, "height": h, "tabOrder": self.n * 100},
            "visual": visual,
        }
        vco = visual.setdefault("visualContainerObjects", {})
        if title is not None:
            vco["title"] = [{"properties": {"show": lit(True), "text": lit(title), "fontSize": num(11), "bold": lit(True), "fontColor": color(TEXT)}}]
        elif "title" not in vco:
            vco["title"] = [{"properties": {"show": lit(False)}}]
        auto = visual.pop("_alt", None)
        alt = alt or auto
        if alt:
            vco["general"] = [{"properties": {"altText": lit(alt)}}]
        if container:
            for k, val in container.items():
                vco[k] = val
        if filters:
            v["filterConfig"] = {"filters": [f() if callable(f) else f for f in filters]}
        self.visuals.append(v)
        return v


def query(roles: dict, sort=None):
    q = {"queryState": {r: {"projections": [proj(f) if not isinstance(f, tuple) else proj(*f) for f in fs]} for r, fs in roles.items()}}
    if sort:
        field, direction = sort
        q["sortDefinition"] = {"sort": [{"field": field, "direction": direction}], "isDefaultSort": False}
    return q


def textbox(paragraphs):
    """paragraphs: list of list of (text, style dict)."""
    paras = []
    for runs in paragraphs:
        tr = []
        for text, style in runs:
            st = {"fontFamily": "Segoe UI", "fontSize": "11pt", "color": TEXT}
            st.update(style)
            tr.append({"value": text, "textStyle": st})
        paras.append({"textRuns": tr})
    return {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": paras}}]},
            "visualContainerObjects": {"background": [{"properties": {"show": lit(False)}}], "border": [{"properties": {"show": lit(False)}}]}}


def card(measure, label=None, size=24, colour=DARK_BLUE):
    vis = {"_alt": f"Card showing {label or measure}", "visualType": "card", "query": query({"Values": [(M(measure), label) if label else M(measure)]}),
           "objects": {"labels": [{"properties": {"fontSize": num(size), "color": color(colour), "fontFamily": lit("Segoe UI Semibold")}}],
                       "categoryLabels": [{"properties": {"show": lit(True), "fontSize": num(9), "color": color(DARK_GREY)}}]}}
    return vis


def chart(vtype, category=None, values=(), series=None, sort=None, labels=True, colour=None, legend=None, measure_colour=None, extra=None):
    roles = {}
    if category is not None:
        roles["Category"] = category if isinstance(category, list) else [category]
    roles["Y"] = list(values)
    if series is not None:
        roles["Series"] = [series]
    vis = {"visualType": vtype, "query": query(roles, sort)}
    objs = {"labels": [{"properties": {"show": lit(labels), "fontSize": num(8), "color": color(DARK_GREY)}}]}
    if legend is not None:
        objs["legend"] = [{"properties": {"show": lit(legend), "position": lit("Top")}}]
    if colour:
        objs["dataPoint"] = [{"properties": {"fill": color(colour)}}]
    if measure_colour:
        objs["dataPoint"] = [{"properties": {"fill": measure_colour}, "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]
    if extra:
        objs.update(extra)
    vis["objects"] = objs
    return vis


def table(columns, sort=None, extra=None):
    vis = {"visualType": "tableEx", "query": query({"Values": columns}, sort),
           "objects": {"columnHeaders": [{"properties": {"fontColor": color(WHITE), "backColor": color(NHS_BLUE), "fontSize": num(9)}}],
                       "values": [{"properties": {"fontSize": num(9)}}],
                       "grid": [{"properties": {"rowPadding": num(2)}}]}}
    if extra:
        for k, v in extra.items():
            vis["objects"].setdefault(k, []).extend(v)
    return vis


def matrix(rows, columns, values, extra=None):
    vis = {"visualType": "pivotTable", "query": query({"Rows": rows, "Columns": columns, "Values": values}),
           "objects": {"columnHeaders": [{"properties": {"fontColor": color(WHITE), "backColor": color(NHS_BLUE), "fontSize": num(9)}}],
                       "rowHeaders": [{"properties": {"fontSize": num(9)}}],
                       "values": [{"properties": {"fontSize": num(9)}}]}}
    if extra:
        vis["objects"].update(extra)
    return vis


def field_label(field):
    """Readable name of a column reference, for default alt text."""
    try:
        return field["Column"]["Property"].replace("_", " ")
    except (KeyError, TypeError):
        return "selection"


def slicer(field, mode="Dropdown", single=False, header=None):
    vis = {"_alt": f"Slicer: {header or field_label(field)}", "visualType": "slicer", "query": query({"Values": [field]}),
           "objects": {"data": [{"properties": {"mode": lit(mode)}}],
                       "selection": [{"properties": {"singleSelect": lit(single), "strictSingleSelect": lit(single)}}],
                       "header": [{"properties": {"show": lit(True), "fontColor": color(TEXT), "textSize": num(9)} | ({"text": lit(header)} if header else {})}]}}
    return vis


def field_param_visual(vtype, category, param_table, measures):
    vis = chart(vtype, category=category, values=[M(m) for m in measures], legend=False)
    vis["query"]["queryState"]["Y"]["fieldParameters"] = [{"parameterExpr": C(param_table, param_table), "index": 0, "length": len(measures)}]
    return vis


def nav_button(label, target_page, fill=NHS_BLUE, font=WHITE, size=12):
    return {
        "visualType": "actionButton",
        "objects": {
            "icon": [{"properties": {"shapeType": lit("blank")}, "selector": {"id": "default"}}],
            "text": [{"properties": {"show": lit(True)}}, {"properties": {"text": lit(label), "fontColor": color(font), "fontSize": num(size),
                                     "fontFamily": lit("Segoe UI Semibold"), "horizontalAlignment": lit("left"),
                                     "verticalAlignment": lit("middle"), "leftMargin": num(12)}, "selector": {"id": "default"}}],
            "fill": [{"properties": {"show": lit(True)}}, {"properties": {"fillColor": color(fill), "transparency": num(0)}, "selector": {"id": "default"}}],
            "outline": [{"properties": {"show": lit(False)}}],
        },
        "visualContainerObjects": {
            "visualLink": [{"properties": {"show": lit(True), "type": lit("PageNavigation"), "navigationSection": lit(target_page),
                                           "tooltip": lit(f"Go to {label}")}}],
            "background": [{"properties": {"show": lit(False)}}],
            "border": [{"properties": {"show": lit(False)}}],
        },
    }


def header(page: Page, home=True):
    page.add(textbox([[(page.title, {"fontSize": "18pt", "fontWeight": "bold", "color": WHITE, "fontFamily": "Segoe UI Semibold"})],
                      [(page.subtitle, {"fontSize": "10pt", "color": WHITE})]]),
             0, 0, W, 64, container={"background": [{"properties": {"show": lit(True), "color": color(NHS_BLUE), "transparency": num(0)}}]})
    if home:
        page.add(nav_button("Home", "p00_home", fill=DARK_BLUE, size=11), W - 112, 14, 96, 36)


def footer(page: Page, text):
    page.add(textbox([[(text, {"fontSize": "8pt", "color": DARK_GREY})]]), 16, H - 34, W - 32, 30)


SOURCE = ("Source: NHS England, Hospital Episode Statistics, Admitted Patient Care 2024-25 (OGL v3.0). Published aggregates; "
          "values of 1 to 5 suppressed (*) and excluded. Provider counts rounded by NHS England.")

# ----------------------------------------------------------------------------
# Pages
# ----------------------------------------------------------------------------
PAGES: list[Page] = []

NAV = [
    ("p01_exec", "Executive Summary", "Headline activity, admission mix and long waits"),
    ("p02_regional", "Regional Benchmarking", "Seven NHS England regions compared"),
    ("p03_waits", "Elective Long Waits", "Wait bands, skew and 18 months plus"),
    ("p04_provider", "Provider Benchmarking and Outliers", "RH8 and mean-wait outliers"),
    ("p05_eye", "Independent Sector Eye Care", "CHEC, SpaMedica, Optegra, Newmedica, NHS"),
    ("p06_equity", "Deprivation and Health Equity", "IMD gradient and ethnicity recording"),
    ("p07_clinical", "Clinical Demand", "Diagnoses, procedures and specialties"),
    ("p08_demographics", "Demographics", "Age, gender and ethnicity"),
    ("p09_dq", "Data Quality", "Control totals, suppression, reconciliation"),
    ("p10_method", "Methodology and Limitations", "Definitions, caveats and sources"),
]

# ---- 0 Home ----
p = Page("p00_home", "Home", "NHS Hospital Inpatient Activity, England 2024-25",
         "Hospital Episode Statistics, Admitted Patient Care | Power BI semantic model with data quality reconciliation")
header(p, home=False)
for i, (meas, lab) in enumerate([("Total FCEs", "Finished consultant episodes"), ("Waited 18 Months Plus", "Elective admissions that waited 18 months plus"),
                                 ("Emergency Rate %", "Emergency share of admissions"), ("Deprivation Emergency Ratio", "Emergency admissions, most vs least deprived decile")]):
    p.add(card(meas, lab, 28), 16 + i * 316, 80, 300, 110, alt=f"KPI card: {lab}")
for i, (pid, label, sub) in enumerate(NAV):
    col, row = i % 5, i // 5
    p.add(nav_button(f"{label}", pid, fill=NHS_BLUE if row == 0 else DARK_BLUE, size=12), 16 + col * 251, 210 + row * 118, 239, 70)
    p.add(textbox([[(sub, {"fontSize": "9pt", "color": DARK_GREY})]]), 16 + col * 251, 282 + row * 118, 239, 36)
p.add(textbox([
    [("Key findings", {"fontSize": "12pt", "fontWeight": "bold", "color": DARK_BLUE})],
    [("One trust, Royal Devon (RH8), recorded 27,640 of England's 72,587 completed waits of 18 months plus (38%). That is treated as a data quality question before a performance one.", {"fontSize": "10pt"})],
    [("Emergency admissions rise steadily from the least to the most deprived decile (ratio 1.60, crude counts, not age-standardised).", {"fontSize": "10pt"})],
    [("Waits shown are completed waits of patients admitted during the year (decision to admit to admission), not the current waiting list and not the RTT clock.", {"fontSize": "10pt"})],
]), 16, 456, 820, 200)
p.add(card("DQ Checks Summary", "Data quality control totals", 16, colour="#007F3B"), 852, 456, 412, 90, alt="Data quality checks passing")
p.add(nav_button("Open the Data Quality page", "p09_dq", fill=PALE_GREY, font=DARK_BLUE, size=11), 852, 556, 412, 40)
footer(p, SOURCE + " Built in Power BI Desktop from the GitHub repo gatemediang/nhs-iinpatients-analystics.")
PAGES.append(p)

# ---- 1 Executive Summary ----
p = Page("p01_exec", "Executive Summary", "Executive Summary", "Headline activity for England or the selected region. Select a region to compare.")
header(p)
p.add(slicer(C("dim_organisation", "region_name"), header="Region"), 16, 72, 260, 56,
      filters=[lambda: cat_filter("dim_organisation", "org_level", ["REGION"]), lambda: cat_filter("dim_organisation", "is_wales", [True], negate=True)])
kpis = [("Total FCEs", None), ("Total FAEs", None), ("Emergency Rate %", None), ("Mean Elective Wait (Days)", "Mean wait, decision to admit (days)"),
        ("Waited 18 Months Plus", None), ("Day Case Rate %", "Day case rate (all FCEs)")]
for i, (meas, lab) in enumerate(kpis):
    p.add(card(meas, lab, 20), 292 + i * 162, 72, 154, 92, alt=f"KPI card {meas}")
p.add(chart("donutChart", category=C("dim_measure", "measure_name"), values=[M("Admissions by Method")], legend=True),
      16, 180, 400, 250, title="Admission type breakdown (FAEs)", alt="Donut chart of admissions by method",
      filters=[lambda: cat_filter("dim_measure", "measure_group", ["Admission method"])])
p.add(chart("barChart", category=C("dim_organisation", "region_name"), values=[M("Total FCEs")], sort=(M("Total FCEs"), "Descending"), colour=NHS_BLUE),
      432, 180, 410, 250, title="Regional FCE distribution", alt="Bar chart of FCEs by region", filters=REGIONS_ONLY)
p.add(chart("columnChart", category=C("dim_wait_band", "wait_band_group"), values=[M("Elective Admissions with Recorded Wait")], colour=BRIGHT_BLUE),
      858, 180, 406, 250, title="Elective wait band profile (completed waits)", alt="Column chart of elective admissions by wait band")
p.add(chart("clusteredColumnChart", category=None, values=[M("Emergency Admissions"), M("Waiting List Admissions"), M("Planned Admissions"), M("Other Admissions")], legend=True),
      16, 446, 400, 236, title="Elective vs emergency split", alt="Column chart of emergency, waiting list, planned and other admissions")
p.add(textbox([
    [("Key messages", {"fontSize": "12pt", "fontWeight": "bold", "color": DARK_BLUE})],
    [("Emergency admissions are 35.8% of FAEs in England; waiting list admissions outnumber planned admissions 2.78 to 1 (admission mix, not capacity).", {"fontSize": "10pt"})],
    [("Mean wait from decision to admit is 83.6 days (median 34). The South West mean of 125.8 days is driven by one provider: see Provider Benchmarking before drawing conclusions.", {"fontSize": "10pt"})],
    [("Day case rate (38.4%) is across all FCEs including emergencies; it reflects case mix and is not comparable with procedure-level day surgery targets.", {"fontSize": "10pt"})],
]), 432, 446, 832, 236)
footer(p, SOURCE)
PAGES.append(p)

# ---- 2 Regional Benchmarking ----
p = Page("p02_regional", "Regional Benchmarking", "Regional Benchmarking", "Seven NHS England commissioning regions. Wales (Q99) is excluded from comparisons.")
header(p)
p.add(slicer(C("Regional Metric", "Regional Metric"), mode="Basic", single=True, header="Metric"), 16, 72, 240, 230)
p.add(field_param_visual("barChart", C("dim_organisation", "region_name"), "Regional Metric",
                         ["Total FCEs", "Mean Elective Wait (Days)", "Waited 18 Months Plus", "Emergency Rate %", "Day Case Rate %"]),
      272, 72, 560, 300, title="Regions on the selected metric", alt="Bar chart of regions on the selected metric", filters=REGIONS_ONLY)
p.add(chart("barChart", category=C("dim_organisation", "region_name"), values=[M("Mean Elective Wait (Days)")], sort=(M("Mean Elective Wait (Days)"), "Descending"), colour=DARK_BLUE),
      848, 72, 416, 300, title="Regional wait comparison: mean days, decision to admit", alt="Bar chart of mean elective wait by region", filters=REGIONS_ONLY)
p.add(textbox([[("England mean 83.6 days. South West 125.8 days, of which most of the difference comes from RH8 (South West excluding RH8 is about 80 days, an estimate weighted by wait band counts).", {"fontSize": "9pt", "color": DARK_GREY})]]),
      16, 312, 240, 140)
p.add(matrix([C("dim_organisation", "region_name")], [C("dim_wait_band", "wait_band_group")], [M("Elective Admissions with Recorded Wait")]),
      16, 388, 816, 290, title="Elective admissions by wait band and region (completed waits)", alt="Matrix of wait bands by region", filters=REGIONS_ONLY)
p.add(table([C("dim_organisation", "region_name"), M("Total FCEs"), M("Emergency Rate %"), M("Day Case Rate %"), M("Mean Length of Stay (Days)")],
            sort=(M("Total FCEs"), "Descending")),
      848, 388, 416, 290, title="Activity and mix by region", alt="Table of regional activity", filters=REGIONS_ONLY)
footer(p, "Wales (Q99) is published at region level in HES but is not an English commissioning region, so it is excluded here. A filled map is not used because it needs Bing/Azure Maps services. " + SOURCE)
PAGES.append(p)

# ---- 3 Elective Long Waits ----
p = Page("p03_waits", "Elective Long Waits", "Elective Long Waits", "Completed waits of patients admitted in 2024-25, decision to admit to admission. Not the current waiting list.")
header(p)
for i, (meas, lab) in enumerate([("Waited 18 Months Plus", None), ("Long Waits 6 Months Plus", None), ("Waited 18 Months Plus % of Long Waits", "18m+ as % of 6m+ waits"),
                                 ("Mean Elective Wait (Days)", "Mean wait (days)"), ("Median Elective Wait (Days)", "Median wait (days)")]):
    p.add(card(meas, lab, 20), 16 + i * 210, 72, 198, 88, alt=f"KPI card {meas}")
p.add(slicer(C("dim_organisation", "region_name"), header="Region"), 1066, 72, 198, 56,
      filters=REGIONS_ONLY)
p.add(chart("columnChart", category=C("dim_wait_band", "wait_band"), values=[M("Elective Admissions with Recorded Wait")], colour=NHS_BLUE),
      16, 176, 500, 240, title="Wait time distribution: skew towards short waits", alt="Column chart of the eight wait bands")
p.add(chart("hundredPercentStackedBarChart", category=C("dim_organisation", "region_name"), values=[M("Elective Admissions with Recorded Wait")],
            series=C("dim_wait_band", "wait_band_group"), legend=True),
      532, 176, 732, 240, title="Share of elective admissions in each wait band, by region", alt="100% stacked bar of wait bands by region", filters=REGIONS_ONLY)
p.add(chart("barChart", category=C("dim_organisation", "region_name"), values=[M("Waited 18 Months Plus")], sort=(M("Waited 18 Months Plus"), "Descending"), colour=RED),
      16, 432, 420, 250, title="Regional 18 months plus distribution", alt="Bar chart of 18 month plus waits by region", filters=REGIONS_ONLY)
p.add(table([C("dim_organisation", "region_name"), M("Waited 18 Months Plus"), M("Share of England 18m+ Waits"), M("Waited 12 to 18 Months"), M("Long Waits 6 Months Plus"), M("Waited 18 Months Plus %")],
            sort=(M("Waited 18 Months Plus"), "Descending")),
      452, 432, 520, 250, title="Regions ranked by 18 months plus waits", alt="Table of regions ranked by long waits", filters=REGIONS_ONLY)
p.add(slicer(C("Scenario Reduction", "Scenario Reduction"), mode="Basic", single=True, header="What-if: reduce 18m+ waits by %"), 988, 432, 276, 130)
p.add(card("Waited 18 Months Plus (Scenario)", "18m+ waits under scenario (illustrative)", 18, colour=RED), 988, 572, 276, 110, alt="Scenario card")
footer(p, "Wait bands count elective admissions during the year by time from decision to admit. They are completed waits, never a backlog. " + SOURCE)
PAGES.append(p)

# ---- 4 Provider Benchmarking ----
p = Page("p04_provider", "Provider Benchmarking and Outliers", "Provider Benchmarking and Outliers",
         "Providers only. Red = mean wait above the IQR upper fence (min 100 waits). Right-click a provider > Drill through for detail.")
p.filters = [cat_filter("dim_organisation", "org_level", ["PROVIDER"])]
header(p)
p.add(slicer(C("dim_organisation", "region_name"), header="Region (ODS)"), 16, 72, 240, 56)
p.add(slicer(C("dim_organisation", "provider_group"), header="Provider group"), 16, 136, 240, 56)
p.add(card("Provider Outlier Count", "Mean-wait outliers", 22, colour=RED), 16, 200, 240, 84, alt="Count of outlier providers")
p.add(card("Provider Mean Wait Upper Fence (Days)", "Upper fence (days)", 22), 16, 292, 240, 84, alt="IQR upper fence")
p.add(card("Sites", "Providers in view", 22), 16, 384, 240, 84, alt="Providers in view")
scatter = {"visualType": "scatterChart",
           "query": query({"Category": [C("dim_organisation", "org_label")], "X": [M("Waiting List Admissions")], "Y": [M("Mean Elective Wait (Days)")],
                           "Size": [M("Waited 18 Months Plus")]}),
           "objects": {"dataPoint": [{"properties": {"fill": measure_color("Provider Highlight Colour")}, "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}],
                       "categoryLabels": [{"properties": {"show": lit(False)}}]}}
p.add(scatter, 272, 72, 600, 400, title="Waiting list admissions vs mean elective wait (bubble size = 18m+ waits)",
      alt="Scatter of providers by waiting list admissions and mean wait, outliers in red")
p.add(textbox([
    [("RH8 Royal Devon", {"fontSize": "12pt", "fontWeight": "bold", "color": RED})],
    [("27,640 of England's 72,587 waits of 18 months plus (38%) and 88% of the South West's 31,415. Mean wait 339 days.", {"fontSize": "10pt"})],
    [("This concentration should be checked as a recording issue (for example decision-to-admit dates on validated pathways) before it is read as regional failure. South West excluding RH8: about 80 days.", {"fontSize": "10pt"})],
]), 888, 72, 376, 200)
p.add(table([C("dim_organisation", "org_label"), M("Waited 18 Months Plus"), M("Share of England 18m+ Waits"), M("Share of Region 18m+ Waits"),
             M("Region Mean Wait excl. Selected Provider")], sort=(M("Waited 18 Months Plus"), "Descending")),
      888, 280, 376, 192, title="Top contributors to 18m+ waits", alt="Table of providers by 18 month plus waits")
p.add(table([C("dim_organisation", "org_label"), C("dim_organisation", "region_name"), C("dim_organisation", "provider_group"), M("Total FCEs"),
             M("Waiting List Admissions"), M("Mean Elective Wait (Days)"), M("Median Elective Wait (Days)"), M("Waited 18 Months Plus"),
             M("Provider Rank by 18m+ Waits"), M("Emergency Rate %"), M("Day Case Rate %"), M("Provider Mean Wait Outlier Flag")],
            sort=(M("Mean Elective Wait (Days)"), "Descending"),
            extra={"values": [{"properties": {"fontColor": measure_color("Provider Highlight Colour")}, "selector": {"metadata": "_Measures.Mean Elective Wait (Days)"}}]}),
      16, 488, 1248, 194, title="Ranked provider table", alt="Ranked table of providers")
footer(p, "Provider regions come from the NHS ODS trust list; independent sector sites are 'Independent sector / unmapped'. " + SOURCE)
PAGES.append(p)

# ---- 5 Independent Sector Eye Care ----
p = Page("p05_eye", "Independent Sector Eye Care", "Independent Sector Eye Care",
         "Eye procedure FCEs (OPCS-4 chapter C) by provider group. CHEC Preston (Z9G5F) highlighted. Procedure detail by provider is only available at chapter level.")
p.filters = [cat_filter("dim_organisation", "provider_group", ["CHEC", "SpaMedica", "Optegra", "Newmedica", "NHS trust"])]
header(p)
groups_sort = (M("Eye Procedure FCEs"), "Descending")
p.add(chart("barChart", category=C("dim_organisation", "provider_group"), values=[M("Eye Procedure FCEs")], sort=groups_sort, colour=NHS_BLUE),
      16, 72, 410, 220, title="Eye procedure FCEs by provider group", alt="Bar chart of eye procedure FCEs by provider group")
p.add(chart("barChart", category=C("dim_organisation", "provider_group"), values=[M("Mean Elective Wait (Days)")], sort=groups_sort, colour=DARK_BLUE),
      436, 72, 410, 220, title="Mean elective wait (days, wait-band weighted)", alt="Bar chart of mean elective wait by provider group")
p.add(chart("barChart", category=C("dim_organisation", "provider_group"), values=[M("Day Case Rate %")], sort=groups_sort, colour=AQUA),
      856, 72, 408, 220, title="Day case rate (all FCEs)", alt="Bar chart of day case rate by provider group")
p.add(table([C("dim_organisation", "provider_group"), M("Sites"), M("Eye Procedure FCEs"), M("Share of England Eye Procedure FCEs %"),
             M("Eye Procedure FCEs per Site"), M("Eye Procedure Share of FCEs %"), M("Mean Elective Wait (Days)")], sort=groups_sort),
      16, 304, 600, 180, title="Provider group comparison", alt="Table comparing provider groups")
for i, (meas, lab) in enumerate([("Eye Procedure FCEs", "CHEC Preston eye FCEs"), ("Waiting List Admissions", "CHEC Preston waiting list admissions"),
                                 ("Elective Admissions with Recorded Wait", "Admissions with a recorded wait")]):
    p.add(card(meas, lab, 20, colour="#7A5A00" if i == 0 else DARK_BLUE), 632 + i * 212, 304, 200, 90,
          alt=f"CHEC Preston {lab}", filters=[lambda: cat_filter("dim_organisation", "org_code", ["Z9G5F"])],
          container={"border": [{"properties": {"show": lit(True), "color": color(YELLOW), "width": num(3)}}]})
p.add(textbox([[("Data quality finding: HES publishes zero in every wait band and no mean or median wait for CHEC sites, so waits cannot be compared for CHEC (blank, not zero days). Day case rate is across all FCEs; procedure-level rates (e.g. C75 lens 99.4%) are national only.", {"fontSize": "9pt", "color": DARK_GREY})]]),
      632, 402, 632, 82)
p.add(table([C("dim_organisation", "org_label"), M("Eye Procedure FCEs"), M("Eye Procedure Share of FCEs %"), M("Day Case Rate %"),
             M("Mean Elective Wait (Days)"), M("Median Elective Wait (Days)"), M("Waited 18 Months Plus")], sort=(M("Eye Procedure FCEs"), "Descending"),
            extra={"values": [{"properties": {"backColor": measure_color("Provider Highlight Colour")}, "selector": {"metadata": "_Measures.Eye Procedure FCEs"}},
                              {"properties": {"fontColor": color(WHITE)}, "selector": {"metadata": "_Measures.Eye Procedure FCEs"}}]}),
      16, 496, 1248, 186, title="CHEC sites (27): eye activity and waits", alt="Table of CHEC sites",
      filters=[lambda: cat_filter("dim_organisation", "is_chec_site", [True])])
footer(p, "Provider groups are identified from published provider names (CHEC, SpaMedica, Optegra, Newmedica). Values are rounded by NHS England. " + SOURCE)
PAGES.append(p)

# ---- 6 Deprivation and Health Equity ----
p = Page("p06_equity", "Deprivation and Health Equity", "Deprivation and Health Equity",
         "England, by IMD decile of residence (D1 = most deprived). Crude counts, not age-standardised.")
header(p)
for i, (meas, lab) in enumerate([("Deprivation Emergency Ratio", "Emergency admissions, most / least deprived"), ("Deprivation Emergency Gap", "Extra emergency admissions, D1 vs D10"),
                                 ("Deprivation FCE Uplift %", "More FCEs in D1 than D10"), ("Deprivation Bed Day Uplift %", "More bed days in D1 than D10"),
                                 ("Ethnicity Not Stated Rate %", "Ethnicity not stated or not known")]):
    p.add(card(meas, lab, 20, colour=RED if i == 4 else DARK_BLUE), 16 + i * 250, 72, 238, 88, alt=f"KPI card {lab}")
p.add(slicer(C("Deprivation Metric", "Deprivation Metric"), mode="Basic", single=True, header="Metric"), 16, 176, 200, 200)
p.add(field_param_visual("columnChart", C("dim_imd_decile", "imd_short_label"), "Deprivation Metric",
                         ["IMD Emergency Admissions", "IMD Bed Days", "IMD FCEs", "IMD Emergency Rate %"]),
      232, 176, 620, 260, title="Deprivation gradient by IMD decile", alt="Column chart of the selected metric by IMD decile")
p.add(chart("clusteredColumnChart", category=C("dim_imd_decile", "imd_short_label"), values=[M("IMD FCEs"), M("IMD Bed Days")], legend=True),
      868, 176, 396, 260, title="FCE and bed day burden by decile", alt="Clustered columns of FCEs and bed days by IMD decile")
p.add(chart("barChart", category=C("dim_ethnicity", "ethnic_group_broad"), values=[M("Ethnicity FCEs (National)")], sort=None, colour=BRIGHT_BLUE),
      16, 452, 520, 230, title="FCEs by ethnic group (England)", alt="Bar chart of FCEs by broad ethnic group")
p.add(textbox([
    [("Reading this page", {"fontSize": "12pt", "fontWeight": "bold", "color": DARK_BLUE})],
    [("Emergency admissions rise from 521,340 in the least deprived decile to 832,523 in the most deprived (ratio 1.60). IMD deciles hold roughly equal populations, so crude counts are a fair first comparison, but they are not age-standardised and say nothing about cause.", {"fontSize": "10pt"})],
    [("13.0% of FCEs have ethnicity not stated or not known, which limits equity analysis by ethnicity (Core20PLUS5).", {"fontSize": "10pt"})],
]), 552, 452, 712, 230)
footer(p, SOURCE)
PAGES.append(p)

# ---- 7 Clinical Demand ----
p = Page("p07_clinical", "Clinical Demand", "Clinical Demand", "Primary diagnosis chapters, procedure groups and specialties.")
header(p)
p.add(chart("barChart", category=C("dim_diagnosis_chapter", "chapter_label"), values=[M("Admissions by Diagnosis Chapter")],
            sort=(M("Admissions by Diagnosis Chapter"), "Descending"), colour=NHS_BLUE),
      16, 72, 460, 340, title="FAEs by ICD-10 chapter of primary diagnosis", alt="Bar chart of admissions by ICD-10 chapter")
p.add(chart("barChart", category=C("dim_procedure_group", "procedure_group_label"), values=[M("FCEs by Procedure Group")],
            sort=(M("FCEs by Procedure Group"), "Descending"), colour=AQUA),
      492, 72, 440, 340, title="FCEs by procedure group (OPCS-4 chapter)", alt="Bar chart of FCEs by procedure group")
p.add(card("No Procedure FCEs", "FCEs with no procedure (medical admissions)", 20), 948, 72, 316, 88)
p.add(card("No Procedure % of FCEs", "Share of FCEs with no procedure", 20), 948, 168, 316, 88)
p.add(card("Mental Health Admissions (F00-F99)", "Mental health FAEs (F00-F99) - see caveat", 20, colour=RED), 948, 264, 316, 88)
p.add(textbox([[("Mental health inpatient care is mostly reported in the Mental Health Services Data Set, not HES APC, so F00-F99 here understates demand.", {"fontSize": "9pt", "color": DARK_GREY})]]),
      948, 356, 316, 56)
p.add(table([C("dim_opcs", "opcs_code"), C("dim_opcs", "opcs_chapter"), M("Procedure FCEs (National)"), M("Procedure Day Case FCEs (National)"),
             M("Day Case Rate % by Procedure (National)")], sort=(M("Procedure FCEs (National)"), "Descending")),
      16, 428, 560, 254, title="Day case rate by OPCS-4 procedure, England (3-character)", alt="Table of procedure-level day case rates",
      filters=[lambda: cat_filter("dim_opcs", "code_level", ["3-character"]), lambda: cat_filter("dim_opcs", "opcs_code", ["-", "&"], negate=True)])
p.add(matrix([C("dim_specialty", "specialty")], [C("dim_age_band", "life_stage")], [M("Specialty FCEs by Age Band (National)")],
             extra={"values": [{"properties": {"fontSize": num(9)}}]}),
      592, 428, 672, 254, title="Specialty x age heatmap, England FCEs", alt="Matrix of FCEs by main specialty and life stage")
footer(p, "Procedure and diagnosis code-level files are England only and cannot be split by provider. OPCS-4 code descriptions are not shown (no verified source held). " + SOURCE)
PAGES.append(p)

# ---- 8 Demographics ----
p = Page("p08_demographics", "Demographics", "Demographics", "Age, gender and ethnicity of FCEs, England or the selected region.")
header(p)
p.add(slicer(C("dim_organisation", "region_name"), header="Region"), 16, 72, 240, 56, filters=REGIONS_ONLY)
for i, (meas, lab) in enumerate([("FCEs Aged 75 Plus %", "Aged 75+ share of FCEs"), ("Female % of FCEs", "Female share of FCEs"),
                                 ("FCEs Under 16", "FCEs aged under 16"), ("Ethnicity Not Stated Rate %", "Ethnicity not stated or not known (England)")]):
    p.add(card(meas, lab, 20), 272 + i * 248, 72, 236, 88)
p.add(chart("columnChart", category=C("dim_age_band", "age_band_summary"), values=[M("FCEs by Age Band")], colour=NHS_BLUE),
      16, 176, 760, 280, title="FCEs by age band", alt="Column chart of FCEs by age band")
p.add(chart("donutChart", category=C("dim_measure", "measure_name"), values=[M("FCEs by Gender")], legend=True),
      792, 176, 472, 280, title="Gender split of FCEs", alt="Donut chart of FCEs by gender",
      filters=[lambda: cat_filter("dim_measure", "measure_group", ["Gender"])])
p.add(chart("barChart", category=C("dim_ethnicity", "ethnicity"), values=[M("Ethnicity FCEs (National)")], colour=BRIGHT_BLUE),
      16, 472, 760, 210, title="FCEs by recorded ethnicity (England)", alt="Bar chart of FCEs by ethnicity")
p.add(chart("clusteredColumnChart", category=C("dim_age_band", "life_stage"), values=[M("FCEs by Age Band")], colour=DARK_BLUE),
      792, 472, 472, 210, title="FCEs by life stage", alt="Column chart of FCEs by life stage")
footer(p, "Female FCEs include maternity. Ethnicity breakdown is England only. " + SOURCE)
PAGES.append(p)

# ---- 9 Data Quality ----
p = Page("p09_dq", "Data Quality", "Data Quality", "Control totals from the project brief recomputed from the model, suppression and reconciliation between source files.")
header(p)
p.add(card("DQ Checks Summary", "Checks passing", 18, colour="#007F3B"), 16, 72, 300, 80)
p.add(card("Suppression Rate %", "Planning file values suppressed", 18), 332, 72, 230, 80)
p.add(card("Unmapped Provider Count", "Providers with no ODS region", 18), 578, 72, 230, 80)
p.add(card("Unmapped NHS Provider Count", "NHS codes with no ODS region", 18), 824, 72, 210, 80)
p.add(card("Ethnicity Not Stated Rate %", "Ethnicity not stated / not known", 18, colour=RED), 1050, 72, 214, 80)
p.add(table([C("dq_control_total", "check_group"), C("dq_control_total", "check_name"), M("DQ Expected"), M("DQ Actual"), M("DQ Difference %"), M("DQ Status")],
            extra={"values": [{"properties": {"fontColor": measure_color("DQ Status Colour")}, "selector": {"metadata": "_Measures.DQ Status"}}]}),
      16, 168, 760, 514, title="Control totals and reconciliation (dq_control_total)", alt="Table of data quality checks with pass or fail status")
p.add(chart("clusteredBarChart", category=None, values=[M("Age Recorded %"), M("Gender Recorded %"), M("IMD Recorded %"), M("Ethnicity Recorded %"), M("Procedure Recorded %")], legend=True),
      792, 168, 472, 200, title="Data completeness by dimension", alt="Bar chart of completeness by dimension")
p.add(table([C("dim_organisation", "org_level"), M("Planning Rows"), M("Suppressed Values"), M("Suppression Rate %")]),
      792, 380, 472, 120, title="Suppression by organisation level", alt="Table of suppression by level")
p.add(table([C("dim_organisation", "org_label"), C("dim_measure", "measure_name"), M("Provider Table Value"), M("Provider Table Difference")],
            sort=(M("Provider Table Difference"), "Descending")),
      792, 512, 472, 170, title="Provider table vs planning file", alt="Reconciliation table",
      filters=[lambda: cat_filter("dim_measure", "measure_code", ["FCE_SUM", "FAE_EMERGENCY_SUM", "ELECDUR_CALC_MEAN"])])
footer(p, "Tolerance is exact for published control totals and 0.5% for sums of rounded provider values. Means in the provider table are rounded to whole days. " + SOURCE)
PAGES.append(p)

# ---- 10 Methodology ----
p = Page("p10_method", "Methodology and Limitations", "Methodology and Limitations", "How the model is built, what the measures mean and what they cannot show.")
header(p)
B = {"fontSize": "10pt"}
HD = {"fontSize": "12pt", "fontWeight": "bold", "color": DARK_BLUE}
p.add(textbox([
    [("Data and model", HD)],
    [("Five NHS England HES Admitted Patient Care 2024-25 CSVs (published aggregates, no patient-level data) are read by Power Query straight from the GitHub repo, so the report refreshes in the Power BI Service without a gateway.", B)],
    [("Star schema: 5 fact tables (planning, other breakdowns, procedures, diagnoses, provider table) and conformed dimensions for organisation, measure, wait band, age band, IMD, ethnicity, specialty, ICD-10 and OPCS-4. Measure codes are standardised to upper case; '*' suppression becomes null with an is_suppressed flag.", B)],
    [("Provider regions come from the NHS ODS trust list. Independent sector sites are left as 'Independent sector / unmapped' rather than guessed.", B)],
    [("Every measure lives in _Measures with a description and format string. One helper decides whether a measure reads the England, region or provider rows, so published levels are never added together.", B)],
    [(("Governance: this is the public copy for Publish to web, so it has no row-level security. The governed model in the repo (NHS_HES_Inpatient) has a dynamic Region Manager role keyed on user sign-in. 26 data quality checks reproduce the brief's control totals.")
      if PUBLIC else "Governance: row-level security role Region Manager (dynamic, by user sign-in); 26 data quality checks reproduce the brief's control totals.", B)],
]), 16, 72, 616, 610)
p.add(textbox([
    [("Definitions and limitations", HD)],
    [("Mean and median wait = days from decision to admit to admission, for elective admissions in the year. Not referral to treatment and not the RTT clock.", B)],
    [("Wait bands are completed waits of patients admitted during the year. They are not the current waiting list and are never described as a backlog.", B)],
    [("Day case rate (all FCEs, 38.4%) includes emergencies and reflects case mix; it must not be compared with an 80% day surgery target. Procedure-level rates are England only.", B)],
    [("Deprivation figures are crude counts by IMD decile, not age-standardised, with no causal claim.", B)],
    [("Provider values are rounded by NHS England, so provider sums differ slightly from England totals. Procedure and diagnosis code detail is England only. Mental health inpatient care is mostly outside HES APC.", B)],
    [("Single financial year, so no time intelligence or calculation group is used.", B)],
    [("Sources", HD)],
    [("NHS England, Hospital Admitted Patient Care Activity 2024-25 (OGL v3.0); NHS ODS trust list; NHS Data Dictionary main specialty codes; WHO ICD-10 and OPCS-4 chapters. Code: github.com/gatemediang/nhs-iinpatients-analystics", B)],
]), 648, 72, 616, 610)
PAGES.append(p)

# ---- Hidden drill-through: Provider Detail ----
p = Page("p11_provider_detail", "Provider Detail", "Provider Detail", "Drill-through from any provider visual. Use the back arrow to return.", hidden=True)
header(p, home=False)
p.add({"visualType": "actionButton",
       "objects": {"icon": [{"properties": {"shapeType": lit("back")}, "selector": {"id": "default"}}]},
       "visualContainerObjects": {"visualLink": [{"properties": {"show": lit(True), "type": lit("Back")}}]}}, W - 72, 14, 56, 36)
drill = cat_filter("dim_organisation", "org_label", [], hidden=False)
drill["howCreated"] = "Drillthrough"
del drill["filter"]
p.filters = [drill]
p.binding = {"name": "pb_provider", "type": "Drillthrough", "parameters": [{"name": "param_org", "boundFilter": drill["name"], "fieldExpr": C("dim_organisation", "org_label")}]}
for i, (meas, lab) in enumerate([("Total FCEs", None), ("Emergency Rate %", None), ("Day Case Rate %", None), ("Mean Elective Wait (Days)", "Mean wait (days)"),
                                 ("Median Elective Wait (Days)", "Median wait (days)"), ("Waited 18 Months Plus", None), ("Share of England 18m+ Waits", None)]):
    p.add(card(meas, lab, 18), 16 + i * 178, 72, 170, 84)
p.add(chart("columnChart", category=C("dim_wait_band", "wait_band"), values=[M("Elective Admissions with Recorded Wait")], colour=NHS_BLUE),
      16, 172, 620, 250, title="Wait band profile", alt="Provider wait band profile")
p.add(chart("barChart", category=C("dim_procedure_group", "procedure_group_label"), values=[M("FCEs by Procedure Group")], sort=(M("FCEs by Procedure Group"), "Descending"), colour=AQUA),
      652, 172, 612, 250, title="FCEs by procedure group", alt="Provider procedure groups")
p.add(chart("columnChart", category=C("dim_age_band", "age_band_summary"), values=[M("FCEs by Age Band")], colour=DARK_BLUE),
      16, 438, 620, 244, title="FCEs by age band", alt="Provider age profile")
p.add(chart("barChart", category=C("dim_diagnosis_chapter", "chapter_label"), values=[M("Admissions by Diagnosis Chapter")], sort=(M("Admissions by Diagnosis Chapter"), "Descending"), colour=BRIGHT_BLUE),
      652, 438, 612, 244, title="FAEs by diagnosis chapter", alt="Provider diagnosis chapters")
PAGES.append(p)


# ----------------------------------------------------------------------------
# Theme
# ----------------------------------------------------------------------------
THEME = {
    "name": "NHS Identity",
    "dataColors": [NHS_BLUE, DARK_BLUE, LIGHT_BLUE, AQUA, YELLOW, RED, DARK_GREY, BRIGHT_BLUE, "#768692", "#AE2573", "#ED8B00", "#330072"],
    "background": WHITE, "foreground": TEXT, "tableAccent": NHS_BLUE,
    "good": "#007F3B", "neutral": YELLOW, "bad": RED, "maximum": DARK_BLUE, "center": LIGHT_BLUE, "minimum": PALE_GREY, "null": "#AEB7BD",
    "textClasses": {
        "callout": {"fontSize": 24, "fontFace": "Segoe UI Semibold", "color": DARK_BLUE},
        "title": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": TEXT},
        "header": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": TEXT},
        "label": {"fontSize": 9, "fontFace": "Segoe UI", "color": DARK_GREY},
    },
    "visualStyles": {
        "*": {"*": {
            "background": [{"show": True, "color": {"solid": {"color": WHITE}}, "transparency": 0}],
            "border": [{"show": True, "color": {"solid": {"color": "#D8DDE0"}}, "radius": 4}],
            "dropShadow": [{"show": False}],
            "title": [{"fontColor": {"solid": {"color": TEXT}}, "fontSize": 11, "fontFamily": "Segoe UI Semibold"}],
        }},
        "page": {"*": {
            "background": [{"color": {"solid": {"color": "#F0F4F5"}}, "transparency": 0}],
            "outspace": [{"color": {"solid": {"color": "#F0F4F5"}}, "transparency": 0}],
        }},
    },
}


# ----------------------------------------------------------------------------
# Writers
# ----------------------------------------------------------------------------
def dump(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def main():
    if DEF.exists():
        shutil.rmtree(DEF)
    dump(RPT / "definition.pbir", {"version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    dump(DEF / "version.json", {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    theme_ver = {"visual": V_VISUAL, "page": V_PAGE, "report": V_REPORT}
    dump(DEF / "report.json", {
        "$schema": f"{SCHEMA}/report/{V_REPORT}/schema.json",
        "themeCollection": {"customTheme": {"name": "nhs-theme.json", "reportVersionAtImport": theme_ver, "type": "RegisteredResources"}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": "nhs-theme.json", "path": "nhs-theme.json", "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                     "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True},
    })
    dump(RPT / "StaticResources" / "RegisteredResources" / "nhs-theme.json", THEME)
    dump(ROOT / "theme" / "nhs-theme.json", THEME)
    dump(DEF / "pages" / "pages.json", {"$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json",
                                        "pageOrder": [pg.name for pg in PAGES], "activePageName": "p00_home"})
    for pg in PAGES:
        page = {"$schema": f"{SCHEMA}/page/{V_PAGE}/schema.json", "name": pg.name, "displayName": pg.display,
                "displayOption": "FitToPage", "height": H, "width": W}
        if pg.hidden:
            page["visibility"] = "HiddenInViewMode"
        if pg.filters:
            page["filterConfig"] = {"filters": pg.filters}
        if pg.binding:
            page["pageBinding"] = pg.binding
        dump(DEF / "pages" / pg.name / "page.json", page)
        for v in pg.visuals:
            dump(DEF / "pages" / pg.name / "visuals" / v["name"] / "visual.json", v)
    dump(ROOT / f"{NAME}.pbip", {"$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
                                          "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
                                          "settings": {"enableAutoRecovery": True}})
    print(f"pages {len(PAGES)}, visuals {sum(len(pg.visuals) for pg in PAGES)}")


if __name__ == "__main__":
    main()
