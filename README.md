# NHS HES Inpatient Admissions Analytics — Power BI Intelligence Platform

[![Home page of the NHS Hospital Inpatient Activity, England 2024-25 Power BI report: 23M finished consultant episodes, 73K elective admissions that waited 18 months plus, 35.8% emergency share of admissions, a deprivation ratio of 1.60, navigation tiles for ten report pages and 26 of 26 data quality checks passing](docs/images/hero.png)](https://app.powerbi.com/view?r=eyJrIjoiNjVhZmM0N2YtMWM5MC00NTM5LThlYTgtMjU0ZjgyYWY4NDIyIiwidCI6IjM5NDUxZTFhLTVlMjYtNGZmOC05MGI1LTJlNmEyOGVlNGQ2MSJ9)

> **Hospital Episode Statistics (HES) · Admitted Patient Care · England · Financial Year 2024/25**
> A complete T-SQL/Power BI data model and analytics platform built on 22.5 million NHS inpatient episodes across 573 provider organisations with published activity.

---
**Live Power BI report:** [open the interactive report](https://app.powerbi.com/view?r=eyJrIjoiNjVhZmM0N2YtMWM5MC00NTM5LThlYTgtMjU0ZjgyYWY4NDIyIiwidCI6IjM5NDUxZTFhLTVlMjYtNGZmOC05MGI1LTJlNmEyOGVlNGQ2MSJ9) (Publish to web, no sign-in needed)

**Web report:** https://gatemediang.github.io/nhs-iinpatients-analystics/

## Table of Contents

1. [Project Overview](#project-overview)
2. [Power BI Report (PBIP)](#power-bi-report-pbip)
3. [The Problem This Analysis Solves](#the-problem-this-analysis-solves)
4. [Data Source](#data-source)
5. [Data Dictionary](#data-dictionary)
6. [T-SQL Reference](#t-sql-reference)
7. [Power BI Model Architecture](#power-bi-model-architecture)
8. [DAX Measures Reference](#dax-measures-reference)
9. [Key Insights & Findings](#key-insights--findings)
10. [Report Design Guide](#report-design-guide)
11. [Data Quality Notes](#data-quality-notes)
12. [How to Use This Model](#how-to-use-this-model)
13. [Limitations](#limitations)
14. [References](#references)

---

## Project Overview

This project delivers a documented Power BI analytical model built on NHS England's Hospital Episode Statistics (HES) Admitted Patient Care data for the financial year 2024/25. The model provides a single trusted analytical layer covering inpatient activity, elective waiting times, health inequalities, demographic demand, clinical diagnosis patterns, and provider-level benchmarking.

| Metric | Value |
|--------|-------|
| **Total FCEs analysed** | 22,555,615 |
| **Total FAEs analysed** | 18,468,856 |
| **Total Bed Days** | 48,360,197 |
| **Provider organisations with published FCEs** | 573 |
| **DAX Measures** | 130 (122 visible, in 9 display folders plus hidden helpers) |
| **Model Tables** | 23 (5 fact, 12 dimension, 1 control-total table, 1 RLS mapping, 3 parameter tables, 1 measures table) |
| **Relationships** | 19 (all single direction, many-to-one) |
| **Report pages** | 12 (11 visible + 1 drill-through) |
| **Data quality checks** | 26 control totals, all passing |
| **Reporting Period** | April 2024 – March 2025 |
| **Data Source** | NHS England — NHS Digital HES |

---

## Power BI Report (PBIP)

The Power BI version of the [web report](https://gatemediang.github.io/nhs-iinpatients-analystics/) is in [`powerbi/`](powerbi/) as a Power BI Project (PBIP): a TMDL semantic model and a PBIR report, both plain text so every change is reviewable in git. **[View the live report](https://app.powerbi.com/view?r=eyJrIjoiNjVhZmM0N2YtMWM5MC00NTM5LThlYTgtMjU0ZjgyYWY4NDIyIiwidCI6IjM5NDUxZTFhLTVlMjYtNGZmOC05MGI1LTJlNmEyOGVlNGQ2MSJ9)**

| Path | Contents |
|------|----------|
| `powerbi/NHS_HES_Inpatient.pbip` | Open this in Power BI Desktop |
| `powerbi/NHS_HES_Inpatient.SemanticModel/` | TMDL model: tables, Power Query, relationships, measures, RLS role |
| `powerbi/NHS_HES_Inpatient.Report/` | PBIR report: 12 pages, one JSON file per visual |
| `powerbi/NHS_HES_Inpatient_Public.pbip` | Public copy: the same report and model without the RLS role, because Power BI blocks Publish to web for models with RLS. Built with `--public` |
| `powerbi/theme/nhs-theme.json` | NHS Identity colour theme |
| `powerbi/tools/build_model.py`, `build_report.py` | Python generators that write the model and report (re-run after editing) |
| `data/reference/` | Lookup tables: NHS ODS trust list (provider to region), main specialty codes, ICD-10 and OPCS-4 chapters, measure catalogue, band lookups |

**Refresh with no gateway.** Power Query reads every CSV from `raw.githubusercontent.com` through one parameter (`GitHubDataPath`) and the function `fnGetCsv`. The source is a public web address, so scheduled refresh works in the Power BI Service with anonymous credentials and the privacy level set to Public. No on-premises gateway is needed.

**Data quality is built in.** The table `dq_control_total` holds 26 expected values from the project brief (England FCEs 22,555,615, 18 months plus 72,587, RH8 27,640, deprivation ratio 1.60 and others) and row counts for each file. The `DQ Actual` measure recomputes each one from the model, and the Data Quality page shows PASS or FAIL. All 26 pass. Published values are matched exactly. Sums of NHS-rounded provider values are allowed 0.5%.

**Governance.**
- Every measure lives in `_Measures` with a description and format string.
- One hidden helper (`_Org Level`) picks England, region or provider rows, so published levels are never added together.
- The `Region Manager` role uses dynamic row-level security: `USERPRINCIPALNAME()` is looked up in `security_user_region`. The example users are `@example.org` placeholders; replace them with real accounts.

**Report pages:**

| Page | What it answers |
|------|-----------------|
| Home | Headline cards, navigation tiles, key findings, DQ status |
| Executive Summary | Activity, admission mix, regional FCEs, wait band profile (region slicer) |
| Regional Benchmarking | Seven NHS England regions on a metric chosen with a field parameter; Wales excluded |
| Elective Long Waits | Wait band distribution and share, 18 months plus by region, what-if reduction |
| Provider Benchmarking and Outliers | Scatter of waiting list admissions vs mean wait, IQR outlier flag, RH8 note, ranked table |
| Independent Sector Eye Care | CHEC, SpaMedica, Optegra, Newmedica vs NHS trusts; CHEC Preston highlighted |
| Deprivation and Health Equity | IMD gradient (field parameter), FCE and bed day burden, ethnicity |
| Clinical Demand | ICD-10 chapters, OPCS-4 groups, day case rate by procedure, specialty x age heatmap |
| Demographics | Age bands, gender, ethnicity, life stage |
| Data Quality | Control totals, completeness, suppression, provider table reconciliation |
| Methodology and Limitations | Definitions, caveats and sources |
| Provider Detail (drill-through) | Right-click any provider > Drill through |

**Two versions.** `NHS_HES_Inpatient` is the governed version with row-level security, for sharing inside the tenant. `NHS_HES_Inpatient_Public` is identical but has no RLS role, so it can be shared as a public Publish to web link. Run `python build_model.py --public` and `python build_report.py --public` to rebuild it.

**Changes from the earlier measure list.** These were changed on purpose:
- *Long Wait Severity Score* was dropped because it has no published definition.
- *FCEs per Bed Day* was dropped. It is the inverse of Bed Days per FCE.
- The ">40 high pressure" threshold on the emergency index was dropped because it has no source.
- The "NHS Target" lines on the web page (30% and 63 days) are not reproduced because they have no source.
- The `SES_*` measures are described as spells with zero bed days, not as an Outcomes Framework indicator.

**Row counts.** The figure of 972,151 fact rows in the brief is the four long files (66,323 + 27,969 + 369,250 + 508,002 = 971,544) plus the 607 raw lines of the provider tab file. The model checks each file's count separately.

---

## The Problem This Analysis Solves

This model addresses three questions NHS boards and commissioners ask of inpatient activity: how long elective patients wait for admission, how emergency demand varies with deprivation, and where elective care could shift to day case.

### 1. Elective Waits for Admission

In 2024/25, 72,587 elective admissions in England followed a wait of more than 18 months from decision to admit. This describes completed waits, not the current waiting list: the eight wait bands sum to about 6.1 million, matching elective admissions with a valid wait recorded. The live backlog is measured by RTT incomplete pathways, which this extract does not contain.

Long waits are not spread evenly. The South West recorded 31,415 of the 72,587, but most of these come from a single provider (see Insight 1), so regional comparisons need provider-level drill-down before conclusions are drawn.

**This model supports this by:** wait band measures from under 1 month to 18 months+, the 18 months plus share of long waits, regional and provider comparison visuals, and a What-If parameter for modelling reductions in long waits.



### 2. Health Inequalities — Deprivation & Ethnicity
Emergency admissions rise steadily from the least to the most deprived decile: 832,523 in the most deprived 10% against 521,340 in the least deprived, a ratio of 1.60. The most deprived decile also accounts for 1,921,388 more bed days. Figures are crude counts and are not age-standardised. Additionally, 13% of FCE records have ethnicity coded as Not Stated or Not Known, making equity analysis incomplete.

**This model solves it by:** Providing a full 10-decile IMD deprivation analysis, a Deprivation Emergency Ratio measure, a broad ethnic group column in `dim_ethnicity`, and Ethnicity Not Stated Rate % as a data quality indicator.

### 3. Operational Inefficiency — Day Case Rate
Day cases make up 38.4% of all FCEs in England (8,661,338 of 22,555,615). That figure includes emergency admissions and medical episodes, so it reflects case mix and cannot be compared with day surgery benchmarks, which apply only to selected elective procedures. The useful question is procedure-specific: for procedures suitable for day surgery, which providers treat a lower share of patients as day cases than their peers? Without provider-level visibility on specific procedures, those differences cannot be identified.

**This model solves it by:** Providing Day Case Rate % as a core measure, enabling provider-level benchmarking, and supporting specialty-specific decomposition analysis.

### Additional Problems Addressed

| Problem | How the Model Addresses It |
|---------|---------------------------|
| Ageing demand — 27.5% of FCEs are patients aged 75+ | FCEs Aged 75 Plus measure + `dim_age_band` groupings |
| Gender equity — female admissions 21% higher than male | Male FCEs / Female FCEs / Female % of FCEs measures |
| Clinical pathway — 40% of FCEs have no procedure (medical burden) | No Procedure FCEs measure flagging invisible demand |
| Disease burden — Cancer & Digestive jointly represent 27.2% of all FAEs | 7 clinical diagnosis chapter measures (ICD-10) |
| Provider variation — 592 provider organisations in the planning file | Provider Benchmarking page: IQR outlier flag on mean wait, Emergency Admissions per 100 FCEs, Bed Days per FCE |
| Emergency demand — 35.8% of all admissions are unplanned | Emergency Rate % + Zero Bed Day Emergency Spells measures |

---

## Data Source

### Primary Source
**NHS England — Hospital Episode Statistics (HES), Admitted Patient Care**

| Field | Detail |
|-------|--------|
| **Publisher** | NHS England (formerly NHS Digital) |
| **Dataset** | HES Admitted Patient Care |
| **Financial Year** | 2024–25 (April 2024 – March 2025) |
| **Geographic Coverage** | England |
| **Primary URL** | https://digital.nhs.uk/data-and-information/publications/statistical/hospital-admitted-patient-care-activity |
| **HES Overview** | https://digital.nhs.uk/data-and-information/data-tools-and-services/data-services/hospital-episode-statistics |
| **Data Access** | https://digital.nhs.uk/services/data-access-request-service-dars |
| **Open Data Portal** | https://www.england.nhs.uk/statistics/statistical-work-areas/hospital-activity/ |
| **CORE20PLUS5 Framework** | https://www.england.nhs.uk/about/equality/equality-hub/national-healthcare-inequalities-improvement-programme/core20plus5/ |
| **ICD-10 Reference** | https://www.who.int/standards/classifications/classification-of-diseases |
| **OPCS-4 Reference** | https://classbrowser.nhs.uk/ (NHS Classifications Browser) |
| **IMD Data** | https://www.gov.uk/government/statistics/english-indices-of-deprivation-2019 |
| **Licence** | Open Government Licence v3.0 |

### Data Files Used

| File Name | Description |
|-----------|-------------|
| `hosp-epis-stat-admi-proc-2024-25.csv` | Procedure (OPCS-4) breakdown |
| `hosp-epis-stat-admi-pla-2024-25.csv` | Planning — Provider/Region/England summary |
| `hosp-epis-stat-admi-oth-2024-25.csv` | Other breakdowns (IMD, Ethnicity, Specialty) |
| `hosp-epis-stat-admi-hosp-provider-2024-25-tab.csv` | Hospital provider summary table |
| `hosp-epis-stat-admi-diag-2024-25.csv` | Diagnosis (ICD-10) breakdown |

---

## T-SQL Reference

[T-SQL.md](T-SQL.md) has 30 T-SQL blocks covering the same analysis in SQL Server: table creation and BULK INSERT, staging views that turn suppressed `*` values into NULL, and queries for each report area. The T-SQL is meant to be run on SQL Server (2017 or later) or Azure SQL Database. The figures in its comments come from running every block against the CSVs in `data/`, and they match the Power BI model.

---

## Data Dictionary

### Table 1: `hosp-epis-stat-admi-pla-2024-25` — Planning Table
**Description:** Primary fact table containing FCE, FAE, bed day, waiting time and demographic metrics at England, Commissioning Region and NHS Provider level. 66,323 rows. The most important table for national and regional analysis.

#### Source Columns

| Column | Data Type | Description | Example Values |
|--------|-----------|-------------|----------------|
| `UID` | Integer | Unique row identifier | 1, 2, 3... |
| `ORG_LEVEL` | Text | Organisational aggregation level | `ENGLAND`, `REGION`, `PROVIDER` |
| `REPORTING_PERIOD` | Integer | Financial year code: last two digits of each year | `2425` = FY2024/25 |
| `ORG_CODE` | Text | NHS organisation code | `ENGLAND`, `Y56` (region), `RH8` (provider) |
| `ORG_DESCRIPTION` | Text | Full organisation name | `LONDON COMMISSIONING REGION` |
| `MEASURE_TYPE` | Text | Category of measure rows | `Summary`, `Time Waited LOS`, `FCE patient age`, `FCE procedure`, `FAE primary diagnosis chapter`, `FAE first external cause code`, `FCE main specialty consultant` |
| `MEASURE` | Text | Specific metric identifier (see Measure Glossary below) | `FCE_SUM`, `FAE_EMERGENCY_SUM`, `ELECDUR_CALC_Mean` |
| `MEASURE_VALUE` | Text | Numeric value of the measure (text type — suppressed values stored as `*`) | `22555615`, `83.6`, `*` |
| `Table_Order` | Integer | Sort order for table display | 1, 2, 3... |
| `Level_Order` | Integer | Sort order within organisation level | 1, 2, 3... |

#### Measure Glossary — MEASURE Column Values

| MEASURE Code | Full Name | Description | Unit |
|--------------|-----------|-------------|------|
| `FCE_SUM` | Finished Consultant Episodes | Total inpatient episodes under a single consultant | Count |
| `FAE_SUM` | Finished Admission Episodes | Total patient stays (one stay may span multiple FCEs) | Count |
| `FCE_DAY` | Day Case FCEs | Episodes with no overnight stay | Count |
| `FCE_ORDINARY` | Ordinary FCEs | FCEs that are not day cases (FCE_ORDINARY + FCE_DAY = FCE_SUM) | Count |
| `FCE_BED_DAYS` | FCE Bed Days | Total bed days consumed by inpatient episodes | Days |
| `FCE_MALE_SUM` | Male FCEs | FCEs for male patients | Count |
| `FCE_FEMALE_SUM` | Female FCEs | FCEs for female patients | Count |
| `FCE_UNKNOWN_GENDER_SUM` | Unknown Gender FCEs | FCEs where gender is not recorded | Count |
| `FAE_EMERGENCY_SUM` | Emergency Admissions | Unplanned emergency FAEs | Count |
| `FAE_WAITLIST_SUM` | Waiting List Admissions | Patients admitted from elective waiting list | Count |
| `FAE_PLANNED_SUM` | Planned Admissions | Pre-booked elective admissions | Count |
| `FAE_OTHER_SUM` | Other Admissions | Admissions not classified as emergency, waiting list or planned | Count |
| `ELECDUR_CALC_Mean` | Mean Elective Wait | Mean days from decision to admit to admission, for elective admissions during the year | Days |
| `ELECDUR_CALC_Median` | Median Elective Wait | Median days from decision to admit to admission | Days |
| `SPELDUR_CALC_Mean` | Mean Length of Spell | Average inpatient spell duration | Days |
| `UNDER_1MONTH_Sum` | Waited Under 1 Month | Elective admissions where the wait from decision to admit was under 1 month | Count |
| `MONTHS1_2_Sum` | Waited 1–2 Months | Elective admissions after a 1–2 month wait from decision to admit | Count |
| `MONTHS2_3_Sum` | Waited 2–3 Months | Elective admissions after a 2–3 month wait from decision to admit | Count |
| `MONTHS3_6_Sum` | Waited 3–6 Months | Elective admissions after a 3–6 month wait from decision to admit | Count |
| `MONTHS6_9_Sum` | Waited 6–9 Months | Elective admissions after a 6–9 month wait from decision to admit | Count |
| `MONTHS9_12_Sum` | Waited 9–12 Months | Elective admissions after a 9–12 month wait from decision to admit | Count |
| `MONTHS12_18_Sum` | Waited 12–18 Months | Elective admissions after a 12–18 month wait from decision to admit | Count |
| `MONTHS18_ABOVE_Sum` | Waited 18+ Months | Elective admissions after a wait of more than 18 months from decision to admit | Count |
| `SES_ELECTIVE_NDC_ZEPIDUR` | SES Elective | Elective spells with zero bed days that are not day cases | Count |
| `SES_EMERGENCY_NDC_ZEPIDUR` | SES Emergency | Emergency spells with zero bed days that are not day cases | Count |
| `SES_OTHER_NDC_ZEPIDUR` | SES Other | Other spells with zero bed days that are not day cases | Count |
| `Age_0_Sum` through `Age_90_Over_Sum` | Age Band FCEs | FCEs by single year or 5-year age band | Count |
| `A00_B99` through `Z00_Z99` | ICD-10 Chapter FAEs | FAEs by ICD-10 diagnosis chapter code | Count |
| `100` … `960`, `&` | Main Specialty FCEs | FCEs by main specialty code of the consultant (`&` = not known) | Count |
| `No_Procedure_Sum` | No Procedure FCEs | FCEs with no recorded surgical procedure | Count |
| `Arteries_Veins_Sum` through `Upper_Female_Genital_Sum` | Procedure Group FCEs | FCEs by OPCS-4 procedure grouping | Count |

> In the Power BI model, the derived fields live in conformed dimension tables (see Power BI Model Architecture) rather than calculated columns on the fact tables.

---

### Table 2: `hosp-epis-stat-admi-oth-2024-25` — Other Breakdowns
**Description:** Activity breakdowns by IMD Deprivation Decile, Ethnicity, Main Specialty (MAINSPEF), Treatment Specialty (TRETSPEF), and External Cause of Injury (CAUSE_3). 27,969 rows. Key table for equity analysis.

#### Source Columns

| Column | Data Type | Description | Example Values |
|--------|-----------|-------------|----------------|
| `UID` | Integer | Unique row identifier | 1, 2, 3... |
| `Code` | Text | Value within the category (e.g. deprivation decile name, ethnicity description, specialty code) | `Most deprived 10%`, `British (White)`, `300` |
| `Category` | Text | Type of breakdown | `IMD_Decile`, `ETHNICITY`, `MAINSPEF`, `TRETSPEF`, `CAUSE_3` |
| `Measure` | Text | Metric identifier (same vocabulary as pla table) | `FCE_SUM`, `FAE_EMERGENCY_Sum` |
| `Measure_Value` | Decimal | Numeric measure value | 2457589, 832523 |

#### Category Values Reference

| Category | Description | Example Code Values |
|----------|-------------|---------------------|
| `IMD_Decile` | English Index of Multiple Deprivation decile | `Most deprived 10%`, `More deprived 10-20%`... `Least deprived 10%` |
| `ETHNICITY` | ONS ethnicity classification | `British (White)`, `Indian (Asian or Asian British)`, `Caribbean (Black or Black British)`, `Not stated`, `Not known` |
| `MAINSPEF` | Main Specialty of the consultant responsible for the episode | `100` (General Surgery), `300` (General Internal Medicine), `430` (Geriatric Medicine) |
| `TRETSPEF` | Treatment function code — the specialty function under which the patient was treated | 3-digit codes; many match MAINSPEF, but the list is longer (e.g. `102`, `103`) |
| `CAUSE_3` | ICD-10 external cause of injury, 3-character code (V/W/X/Y) | `V01`, `W19`, `X59` |

> In the Power BI model, the derived fields live in conformed dimension tables (see Power BI Model Architecture) rather than calculated columns on the fact tables.

---

### Table 3: `hosp-epis-stat-admi-proc-2024-25` — Procedures
**Description:** FCE activity broken down by OPCS-4 main procedure codes at 4-character (OPERTN_4_01) and 3-character (OPERTN_3_01) levels. 369,250 rows. NHS suppressed values (`*`) replaced with BLANK.

#### Source Columns

| Column | Data Type | Description | Example Values |
|--------|-----------|-------------|----------------|
| `UID` | Integer | Unique row identifier | 1, 2, 3... |
| `Code` | Text | OPCS-4 procedure code (`-` = no procedure) | `C75`, `A01.1`, `-` |
| `Category` | Text | Code granularity level. Both levels cover all FCEs, so add only one level at a time | `OPERTN_3_01` (3-character), `OPERTN_4_01` (4-character) |
| `Measure` | Text | Metric identifier | `FCE_Sum`, `FAE_EMERGENCY_Sum`, `Age_45_49_Sum` |
| `Measure Value` | Decimal | Numeric value (NULL where NHS suppression applied) | 15234, BLANK |

#### OPCS-4 Chapter Reference

| Chapter Letter | Procedure Group |
|----------------|----------------|
| A | Nervous system |
| B | Endocrine system and breast |
| C | Eye |
| D | Ear |
| E | Respiratory tract |
| F | Mouth |
| G | Upper digestive tract |
| H | Lower digestive tract |
| J | Other abdominal organs, principally digestive |
| K | Heart |
| L | Arteries and veins |
| M | Urinary |
| N | Male genital organs |
| P | Lower female genital tract |
| Q | Upper female genital tract |
| R | Female genital tract associated with pregnancy, childbirth and the puerperium |
| S | Skin |
| T | Soft tissue |
| U | Diagnostic imaging, testing and rehabilitation |
| V | Bones and joints of skull and spine |
| W | Other bones and joints |
| X | Miscellaneous operations |
| Y | Subsidiary classification of methods of operation |
| Z | Subsidiary classification of sites of operation |

> In the Power BI model, the derived fields live in conformed dimension tables (see Power BI Model Architecture) rather than calculated columns on the fact tables.

---

### Table 4: `hosp-epis-stat-admi-diag-2024-25` — Diagnoses
**Description:** FCE activity broken down by ICD-10 primary diagnosis codes at 4-character (DIAG_4_01) and 3-character (DIAG_3_01) levels; it also carries FCEs by IMD decile for each code. 508,002 rows — largest table in the model. NHS suppressed values replaced with BLANK.

#### Source Columns

| Column | Data Type | Description | Example Values |
|--------|-----------|-------------|----------------|
| `UID` | Integer | Unique row identifier | 1, 2, 3... |
| `Code` | Text | ICD-10 diagnosis code | `C34.1`, `I21.0`, `J18.9` |
| `Category` | Text | Code granularity level. Both levels cover all FCEs, so add only one level at a time | `DIAG_3_01` (3-character), `DIAG_4_01` (4-character) |
| `Attribute` | Text | Metric identifier (same vocabulary as other tables) | `FCE_SUM`, `FAE_EMERGENCY_Sum` |
| `Value` | Decimal | Numeric value (NULL where NHS suppression applied) | 45000, BLANK |

#### ICD-10 Chapter Reference

| Chapter | ICD-10 Range | Chapter Name |
|---|---|---|
| I | A00–B99 | Certain infectious and parasitic diseases |
| II | C00–D48 | Neoplasms |
| III | D50–D89 | Diseases of the blood and blood-forming organs and certain disorders involving the immune mechanism |
| IV | E00–E90 | Endocrine, nutritional and metabolic diseases |
| V | F00–F99 | Mental and behavioural disorders |
| VI | G00–G99 | Diseases of the nervous system |
| VII | H00–H59 | Diseases of the eye and adnexa |
| VIII | H60–H95 | Diseases of the ear and mastoid process |
| IX | I00–I99 | Diseases of the circulatory system |
| X | J00–J99 | Diseases of the respiratory system |
| XI | K00–K93 | Diseases of the digestive system |
| XII | L00–L99 | Diseases of the skin and subcutaneous tissue |
| XIII | M00–M99 | Diseases of the musculoskeletal system and connective tissue |
| XIV | N00–N99 | Diseases of the genitourinary system |
| XV | O00–O99 | Pregnancy, childbirth and the puerperium |
| XVI | P00–P96 | Certain conditions originating in the perinatal period |
| XVII | Q00–Q99 | Congenital malformations, deformations and chromosomal abnormalities |
| XVIII | R00–R99 | Symptoms, signs and abnormal clinical and laboratory findings, not elsewhere classified |
| XIX | S00–T98 | Injury, poisoning and certain other consequences of external causes |
| XX | V01–Y98 | External causes of morbidity and mortality |
| XXI | Z00–Z99 | Factors influencing health status and contact with health services |
| XXII | U00–U89 | Codes for special purposes |

Chapter titles follow the WHO ICD-10 structure (`data/reference/icd10_chapters.csv`). The planning file publishes FAEs for every chapter except XX (V01–Y98); external causes are published separately as `FAE first external cause code`.

> In the Power BI model, the derived fields live in conformed dimension tables (see Power BI Model Architecture) rather than calculated columns on the fact tables.

---

### Table 5: `hosp-epis-stat-admi-hosp-provider-2024-25-tab` — Provider Table
**Description:** Presentation table with one row for England (Total), one per commissioning region and one per provider (590 providers). 50 columns whose headers are split over two rows, so they load without names. 607 raw lines. About 7% of value cells (1,832 of 25,671) are suppressed (`*`).

| Column | Data Type | Description |
|--------|-----------|-------------|
| `Column1` | Text | NHS Provider Organisation Code |
| `Column2` | Text | NHS Provider Organisation Name |
| `Column3–Column50` | Various | Metric columns (FCEs, admissions by method, waits, length of stay, age bands, bed days); Power Query names them from `PROVIDER_TAB_COLUMNS` in `build_model.py` |

> **Note:** Power Query names the 50 columns, maps the Total row to ENGLAND and unpivots the table into `fact_provider_table` (organisation x measure). It is used to reconcile against the planning file.

---

### Dimension and Support Tables

All lookups are loaded by Power Query from `data/reference/` on GitHub. Fields are never typed into the model by hand.

## Power BI Model Architecture

Star schema with natural keys. Fact tables relate many-to-one to the dimensions, with single-direction filters. Dimensions keyed on measure code (`dim_wait_band`, `dim_age_band`, `dim_procedure_group`, `dim_diagnosis_chapter`, `dim_external_cause`, `dim_specialty`) slice the long planning file by measure. England, region and provider rows share one fact table; the `_Org Level` helper stops them being added together.

| Table | Description |
|-------|-------------|
| `_Measures` | Container for every report measure, organised in display folders 01 to 09 (99 Helpers hidden). |
| `fact_org_measure` | Planning file (hosp-epis-stat-admi-pla). One row per organisation x measure for England, the 7 NHS England commissioning regions, Wales (Q99) and 592 providers. Values stay at the grain NHS England published; '*' suppression is null with is_suppressed = TRUE. |
| `fact_national_breakdown` | Other breakdowns file (hosp-epis-stat-admi-oth). England only: IMD decile, ethnicity, main specialty, treatment function and external cause, each by measure. |
| `fact_procedure` | Procedures file (hosp-epis-stat-admi-proc). England only, by OPCS-4 main procedure code at 3 and 4 characters. Cannot be split by provider. |
| `fact_diagnosis` | Diagnoses file (hosp-epis-stat-admi-diag). England only, by ICD-10 primary diagnosis at 3 and 4 characters. |
| `fact_provider_table` | Presentation provider table (hosp-epis-stat-admi-hosp-provider-tab), reshaped from its wide multi-row-header layout to one row per organisation x measure. Used only to reconcile against the planning file on the Data Quality page. |
| `dim_organisation` | One row per organisation in the planning file: England, regions, Wales and providers. Provider regions come from the NHS ODS trust list (data/reference/ods_trusts.csv); providers with no ODS match, mostly independent sector sites, are 'Independent sector / unmapped' rather than guessed. |
| `dim_measure` | HES measure catalogue (data/reference/measure_catalogue.csv): readable names, groups and units for every standardised measure code across the five files. |
| `dim_wait_band` | The eight HES time-waited bands. They count elective admissions during the year by how long the patient waited from decision to admit. They are completed waits, not the current waiting list. |
| `dim_age_band` | HES age bands at the start of the episode with broader groupings. |
| `dim_external_cause` | First external cause groups for finished admission episodes (planning file). |
| `dim_imd_decile` | Index of Multiple Deprivation deciles of the patient's area of residence. Decile 1 is the most deprived 10%. Deciles hold roughly equal populations, so crude counts are a fair first comparison; figures are not age-standardised. |
| `dim_ethnicity` | Ethnic category as recorded in HES, with broad groups. |
| `dim_specialty` | Main specialty of the consultant (NHS Data Dictionary MAIN SPECIALTY CODE, data/reference/main_specialty.csv). Codes in HES without a description in the seed are left without one. |
| `dim_procedure_group` | Planning-file procedure groups (MEASURE_TYPE 'FCE procedure'), which correspond to OPCS-4 chapters. This is the only procedure split available by provider. |
| `dim_diagnosis_chapter` | ICD-10 chapters used for primary-diagnosis admissions in the planning file (data/reference/icd10_chapters.csv). |
| `dim_opcs` | OPCS-4 main procedure codes found in the procedures file, with chapter. Code descriptions are not included because no verified source is held in the repo. |
| `dim_icd10` | ICD-10 primary diagnosis codes found in the diagnoses file, mapped to chapter by code range. |
| `dq_control_total` | Expected control totals, reconciliations and row counts from the project brief. The DQ measures compute the actual value for each check from the model so the Data Quality page shows PASS or FAIL. |
| `security_user_region` | Row-level security mapping for the Region Manager role: which NHS England region each user may see. Example addresses only; replace with real users in the Service. |
| `Regional Metric`, `Deprivation Metric` | Field parameters that let the reader switch the measure on the Regional and Deprivation pages |
| `Scenario Reduction` | What-if parameter (0 to 50%) for the long-wait scenario |

### Relationship Summary

| From (many) | To (one) |
|-------------|----------|
| `fact_org_measure[org_code]` | `dim_organisation[org_code]` |
| `fact_org_measure[measure_code]` | `dim_measure[measure_code]` |
| `fact_org_measure[measure_code]` | `dim_wait_band[measure_code]` |
| `fact_org_measure[measure_code]` | `dim_age_band[measure_code]` |
| `fact_org_measure[measure_code]` | `dim_procedure_group[measure_code]` |
| `fact_org_measure[measure_code]` | `dim_diagnosis_chapter[measure_code]` |
| `fact_org_measure[measure_code]` | `dim_external_cause[measure_code]` |
| `fact_org_measure[measure_code]` | `dim_specialty[specialty_code]` |
| `fact_national_breakdown[measure_code]` | `dim_measure[measure_code]` |
| `fact_national_breakdown[measure_code]` | `dim_age_band[measure_code]` |
| `fact_national_breakdown[breakdown_key]` | `dim_imd_decile[breakdown_key]` |
| `fact_national_breakdown[breakdown_key]` | `dim_ethnicity[breakdown_key]` |
| `fact_national_breakdown[breakdown_key]` | `dim_specialty[breakdown_key]` |
| `fact_procedure[measure_code]` | `dim_measure[measure_code]` |
| `fact_procedure[opcs_key]` | `dim_opcs[opcs_key]` |
| `fact_diagnosis[measure_code]` | `dim_measure[measure_code]` |
| `fact_diagnosis[icd10_key]` | `dim_icd10[icd10_key]` |
| `fact_provider_table[org_code]` | `dim_organisation[org_code]` |
| `fact_provider_table[measure_code]` | `dim_measure[measure_code]` |

---

## DAX Measures Reference

122 visible measures, generated from `powerbi/tools/build_model.py`. England values were read from the refreshed model in Power BI Desktop. Measures that are blank at England level need a single organisation in context, or apply only at provider level.

Design rules:
- Mean waits for groups of organisations are weighted by wait band counts.
- Medians are shown only for a single organisation.
- Rates use `DIVIDE`.
- National-only breakdowns (IMD, ethnicity, procedures, diagnoses) are labelled "(National)" or noted in the description.

### Folder 01 Activity

| Measure | Format | England value | Description |
|---|---|---|---|
| `Total FCEs` | `#,##0` | 22,555,615 | Finished consultant episodes (FCE_SUM). An FCE is a continuous period of care under one consultant; one admission can contain several FCEs. |
| `Total FAEs` | `#,##0` | 18,468,856 | Finished admission episodes (FAE_SUM): the first FCE of each admission, so roughly the number of admissions. |
| `Total Bed Days` | `#,##0` | 48,360,197 | Bed days across all FCEs (FCE_BED_DAYS). |
| `Ordinary FCEs` | `#,##0` | 13,894,277 | Ordinary (overnight or longer) FCEs (FCE_ORDINARY). |
| `Bed Days per FCE` | `0.00` | 2.14 | Bed days divided by FCEs. Reflects case mix as much as efficiency. |
| `FCEs per FAE` | `0.00` | 1.22 | Average consultant episodes per admission. |
| `Provider Count` | `#,##0` | 573 | Providers in the current filter with a published (non-suppressed) FCE count. |

### Folder 02 Admission Method

| Measure | Format | England value | Description |
|---|---|---|---|
| `Emergency Admissions` | `#,##0` | 6,614,976 | Emergency finished admission episodes (FAE_EMERGENCY_SUM). |
| `Waiting List Admissions` | `#,##0` | 7,322,118 | Elective admissions from the waiting list (FAE_WAITLIST_SUM). |
| `Planned Admissions` | `#,##0` | 2,638,492 | Planned elective admissions, e.g. scheduled repeat procedures (FAE_PLANNED_SUM). A separate admission type, not spare capacity. |
| `Other Admissions` | `#,##0` | 1,893,270 | Other admission methods, e.g. maternity and transfers (FAE_OTHER_SUM). |
| `Elective Admissions` | `#,##0` | 9,960,610 | Waiting list plus planned admissions. |
| `Emergency Rate %` | `0.0%` | 35.8% | Emergency admissions as a share of all FAEs. England 35.8%. |
| `Elective % of Admissions` | `0.0%` | 53.9% | Waiting list plus planned admissions as a share of all FAEs. |
| `Waiting List to Planned Admission Ratio` | `0.00` | 2.78 | Waiting list admissions divided by planned admissions (England 7,322,118 / 2,638,492 = 2.78). Describes the mix of elective admissions; planned admissions are a separate admission type, not spare capacity. |
| `Emergency Admissions per 100 FCEs` | `0.0` | 29.33 | Emergency FAEs per 100 FCEs. No national threshold exists; use for comparison only. |
| `Zero Bed Day Emergency Spells` | `#,##0` | 2,430,157 | Emergency spells with zero bed days that are not day cases (SES_EMERGENCY_NDC_ZEPIDUR), e.g. same-day emergency care discharges. |
| `Admission Method Share %` | `0.0%` | 100.0% | Share of FAEs by admission method; use with dim_measure[measure_name] filtered to the Admission method group. |
| `Admissions by Method` | `#,##0` | 18,468,856 | FAEs by admission method; put dim_measure[measure_name] on the axis. |

### Folder 03 Elective Waits

| Measure | Format | England value | Description |
|---|---|---|---|
| `Mean Elective Wait (Days)` | `0.0` | 83.58 | Mean days from decision to admit to admission for elective admissions during the year (ELECDUR_CALC_Mean). Not referral to treatment and not the RTT clock. For one organisation it is the published value (England 83.6). For a group of providers it is an estimate weighted by each provider's wait band counts. |
| `Median Elective Wait (Days)` | `0` | 34 | Published median days from decision to admit to admission (ELECDUR_CALC_Median). England 34. Medians cannot be combined, so this is blank for groups of organisations. |
| `Mean Length of Stay (Days)` | `0.0` | 4.69 | Mean spell length of stay in days (SPELDUR_CALC_Mean). Published value for one organisation (England 4.7); FAE-weighted estimate for groups. |
| `Elective Admissions with Recorded Wait` | `#,##0` | 6,096,562 | Elective admissions in the year counted by wait band (sum of the eight bands, England about 6.1 million). Completed waits of patients admitted, not the waiting list. Use with dim_wait_band on an axis. |
| `Waited Under 1 Month` | `#,##0` | 2,857,425 | Elective admissions after a wait of under 1 month from decision to admit (UNDER_1MONTH_Sum). |
| `Waited 1 to 3 Months` | `#,##0` | 1,730,742 | Elective admissions after a 1 to 3 month wait (MONTHS1_2 + MONTHS2_3). |
| `Waited 3 to 6 Months` | `#,##0` | 728,786 | Elective admissions after a 3 to 6 month wait (MONTHS3_6_Sum). |
| `Waited 6 to 12 Months` | `#,##0` | 528,533 | Elective admissions after a 6 to 12 month wait (MONTHS6_9 + MONTHS9_12). |
| `Waited 12 to 18 Months` | `#,##0` | 178,489 | Elective admissions after a 12 to 18 month wait (MONTHS12_18_Sum). |
| `Waited 18 Months Plus` | `#,##0` | 72,587 | Elective admissions in the year after a wait of more than 18 months from decision to admit (MONTHS18_ABOVE_Sum). England 72,587. Completed waits, not the current waiting list. |
| `Long Waits 6 Months Plus` | `#,##0` | 779,609 | Elective admissions after a wait of 6 months or more. |
| `Waited 18 Months Plus %` | `0.0%` | 1.2% | Share of elective admissions (with a recorded wait) that waited more than 18 months. |
| `Waited 18 Months Plus % of Long Waits` | `0.0%` | 9.3% | 18 months plus as a share of all waits of 6 months or more. |
| `Wait Band Share %` | `0.0%` | 100.0% | Share of elective admissions in each wait band within the current organisation. |
| `Scenario Reduction %` | `0%` | 0.0% | Selected value of the What-if slider (0 to 50%). |
| `Waited 18 Months Plus (Scenario)` | `#,##0` | 72,587 | Illustrative only: 18 months plus completed waits if they were reduced by the selected percentage. Not a forecast of the waiting list. |

### Folder 04 Day Case

| Measure | Format | England value | Description |
|---|---|---|---|
| `Day Case FCEs` | `#,##0` | 8,661,338 | Day case FCEs (FCE_DAY). England 8,661,338. |
| `Day Case Rate %` | `0.0%` | 38.4% | Day case FCEs as a share of all FCEs (England 38.4%). Includes emergencies, so it reflects case mix and must not be compared with procedure-level day surgery targets such as 80%. |
| `Procedure FCEs (National)` | `#,##0` | 22,555,615 at 3 characters (45,111,213 if 3- and 4-character rows are added together) | England FCEs by OPCS-4 main procedure (proc file). Not available by provider. |
| `Procedure Day Case FCEs (National)` | `#,##0` | 17,322,662 (3- and 4-character rows added together; halve for one level) | England day case FCEs by OPCS-4 main procedure. |
| `Day Case Rate % by Procedure (National)` | `0.0%` | 38.4% | Procedure-level day case rate, England only (FCE_DAY_CASES_Sum / FCE_Sum), e.g. C75 99.4%, H22 97.3%, H25 88.1%. Use with dim_opcs on the axis. |

### Folder 05 Demographics

| Measure | Format | England value | Description |
|---|---|---|---|
| `Male FCEs` | `#,##0` | 10,125,067 | FCEs for male patients. |
| `Female FCEs` | `#,##0` | 12,282,856 | FCEs for female patients. |
| `Gender Unknown FCEs` | `#,##0` | 147,692 | FCEs with gender not known or not specified. |
| `Female % of FCEs` | `0.0%` | 54.5% | Female share of FCEs. Includes maternity, so not a like-for-like comparison of need. |
| `FCEs by Gender` | `#,##0` | 22,555,615 | FCEs by gender; put dim_measure[measure_name] on the axis. |
| `FCEs by Age Band` | `#,##0` | 22,267,153 | FCEs by age band at start of episode; use with dim_age_band on the axis. |
| `FCEs Aged 75 Plus` | `#,##0` | 6,211,987 | FCEs for patients aged 75 or over. |
| `FCEs Aged 75 Plus %` | `0.0%` | 27.5% | Share of FCEs for patients aged 75 or over (England 27.5%). |
| `FCEs Under 16` | `#,##0` | 2,051,973 | FCEs for patients aged under 16. |
| `FCEs Aged 16 to 64` | `#,##0` | 10,325,007 | FCEs for patients aged 16 to 64. |
| `Ethnicity FCEs (National)` | `#,##0` | 22,555,615 | England FCEs by recorded ethnic category (oth file). |
| `Ethnicity Share of FCEs %` | `0.0%` | 100.0% | Share of England FCEs by ethnic group. |
| `Ethnicity Not Stated Rate %` | `0.0%` | 13.0% | FCEs with ethnicity Not stated or Not known (England 13.0%). A data quality risk for equity analysis such as Core20PLUS5. |

### Folder 06 Deprivation and Equity

| Measure | Format | England value | Description |
|---|---|---|---|
| `IMD FCEs` | `#,##0` | 21,905,587 | England FCEs by IMD decile of residence (oth file). |
| `IMD Emergency Admissions` | `#,##0` | 6,477,756 | England emergency FAEs by IMD decile. |
| `IMD Bed Days` | `#,##0` | 46,123,325 | England bed days by IMD decile. |
| `IMD FAEs` | `#,##0` | 17,931,058 | England FAEs by IMD decile. |
| `IMD Emergency Rate %` | `0.0%` | 36.1% | Emergency FAEs as a share of FAEs within each IMD decile. |
| `Most Deprived Emergency Admissions` | `#,##0` | 832,523 | Emergency FAEs, most deprived 10% (832,523). |
| `Least Deprived Emergency Admissions` | `#,##0` | 521,340 | Emergency FAEs, least deprived 10% (521,340). |
| `Deprivation Emergency Ratio` | `0.00` | 1.60 | Emergency admissions, most deprived decile divided by least deprived (832,523 / 521,340 = 1.60). Crude counts, not age-standardised. Deciles have roughly equal populations, so this is a fair crude comparison; it does not show cause. |
| `Deprivation Emergency Gap` | `#,##0` | 311,183 | Absolute difference in emergency FAEs between the most and least deprived deciles. |
| `Most Deprived FCEs` | `#,##0` | 2,457,589 | FCEs, most deprived 10%. |
| `Least Deprived FCEs` | `#,##0` | 1,922,609 | FCEs, least deprived 10%. |
| `Most Deprived Bed Days` | `#,##0` | 5,501,922 | Bed days, most deprived 10%. |
| `Least Deprived Bed Days` | `#,##0` | 3,580,534 | Bed days, least deprived 10%. |
| `Deprivation FCE Uplift %` | `0.0%` | 27.8% | How many more FCEs the most deprived decile has than the least deprived (crude). |
| `Deprivation Bed Day Uplift %` | `0.0%` | 53.7% | How many more bed days the most deprived decile uses than the least deprived (crude). |

### Folder 07 Clinical

| Measure | Format | England value | Description |
|---|---|---|---|
| `Admissions by Diagnosis Chapter` | `#,##0` | 18,468,856 | FAEs by ICD-10 chapter of primary diagnosis (planning file). Use with dim_diagnosis_chapter on the axis. |
| `Cancer Admissions (C00-D48)` | `#,##0` | 2,517,314 | FAEs with a primary diagnosis in ICD-10 C00-D48: Neoplasms. |
| `Digestive Admissions (K00-K93)` | `#,##0` | 2,513,714 | FAEs with a primary diagnosis in ICD-10 K00-K93: Diseases of the digestive system. |
| `Respiratory Admissions (J00-J99)` | `#,##0` | 1,105,324 | FAEs with a primary diagnosis in ICD-10 J00-J99: Diseases of the respiratory system. |
| `Circulatory Admissions (I00-I99)` | `#,##0` | 1,014,464 | FAEs with a primary diagnosis in ICD-10 I00-I99: Diseases of the circulatory system. |
| `Musculoskeletal Admissions (M00-M99)` | `#,##0` | 1,306,159 | FAEs with a primary diagnosis in ICD-10 M00-M99: Musculoskeletal and connective tissue. |
| `Maternity Admissions (O00-O99)` | `#,##0` | 1,317,464 | FAEs with a primary diagnosis in ICD-10 O00-O99: Pregnancy, childbirth and the puerperium. |
| `Mental Health Admissions (F00-F99)` | `#,##0` | 135,157 | FAEs with a primary diagnosis of mental and behavioural disorders. HES Admitted Patient Care excludes most mental health inpatient activity, which is reported in the Mental Health Services Data Set, so this understates mental health demand. |
| `FCEs by Procedure Group` | `#,##0` | 22,553,123 | FCEs by OPCS-4 chapter of main procedure (planning file, available by provider). |
| `No Procedure FCEs` | `#,##0` | 9,017,535 | FCEs with no procedure recorded, largely medical admissions. |
| `No Procedure % of FCEs` | `0.0%` | 40.0% | Share of FCEs with no procedure recorded. |
| `Specialty FCEs (National)` | `#,##0` | 22,555,615 | England FCEs by main specialty of consultant (oth file). |
| `Specialty FCEs by Age Band (National)` | `#,##0` | 22,267,153 | England FCEs by main specialty and age band, for the specialty x age heatmap. |
| `Specialty Mean Length of Stay (National)` | `0.0` | n/a (needs a single check, specialty or provider in context) | Published mean length of stay for one main specialty, England. |
| `Specialty Emergency Rate % (National)` | `0.0%` | 35.8% | Emergency FAEs as a share of FAEs for a main specialty, England. |
| `Diagnosis FCEs (National)` | `#,##0` | 22,555,615 at 3 characters (45,111,181 if 3- and 4-character rows are added together) | England FCEs by ICD-10 primary diagnosis code (diag file). Filter dim_icd10[code_level] to avoid adding 3- and 4-character rows together. |
| `Admissions by External Cause` | `#,##0` | 18,468,856 | FAEs by first external cause group. |

### Folder 08 Provider Benchmarking

| Measure | Format | England value | Description |
|---|---|---|---|
| `Share of England 18m+ Waits` | `0.0%` | 100.0% | Share of England's 18 months plus completed waits. RH8 Royal Devon: 27,640 of 72,587 (38%), which needs a data quality check before it is read as performance. |
| `Share of Region 18m+ Waits` | `0.0%` | n/a (needs a single check, specialty or provider in context) | A provider's share of its region's published 18 months plus waits (RH8: 88% of the South West's 31,415). |
| `Region Mean Wait excl. Selected Provider` | `0.0` | n/a (needs a single check, specialty or provider in context) | Estimated mean elective wait for the selected provider's region with that provider removed, weighted by wait band counts. South West excluding RH8 is about 80 days against 125.8 including it. An estimate, because published means and band counts are rounded. |
| `Provider Mean Wait Upper Fence (Days)` | `0.0` | 179.72 | Upper IQR fence (Q3 + 1.5 x IQR) of provider mean elective waits, across providers with at least 100 recorded elective waits. |
| `Provider Mean Wait Outlier Flag` | `0` | n/a (needs a single check, specialty or provider in context) | 1 when a provider's mean elective wait is above the upper IQR fence and it has at least 100 recorded waits; 0 otherwise. Flags a provider for a data quality and operational check, not a judgement. |
| `Provider Outlier Count` | `#,##0` | 18 | Number of providers flagged as mean wait outliers in the current filter. |
| `Provider Highlight Colour` | `None` | #005EB8 | Conditional formatting colour: red for mean wait outliers, warm yellow for CHEC Preston, aqua for other CHEC sites, NHS blue otherwise. |
| `Provider Rank by 18m+ Waits` | `#,##0` | n/a (needs a single check, specialty or provider in context) | Rank of a provider among all providers by 18 months plus completed waits (1 = most). |
| `Eye Procedure FCEs` | `#,##0` | 1,021,347 | FCEs with a main procedure in OPCS-4 chapter C (Eye), from the planning file so available by provider. |
| `Eye Procedure Share of FCEs %` | `0.0%` | 4.5% | Eye procedure FCEs as a share of all FCEs: how specialised a provider is in eye surgery. |
| `Share of England Eye Procedure FCEs %` | `0.0%` | 100.0% | Share of England's eye procedure FCEs. |
| `Eye Procedure FCEs per Site` | `#,##0` | 1,782.46 | Average eye procedure FCEs per provider site in the group. |
| `Sites` | `#,##0` | 592 | Provider sites in the current filter. |

### Folder 09 Data Quality

| Measure | Format | England value | Description |
|---|---|---|---|
| `Planning Rows` | `#,##0` | 66,323 | Rows loaded from the planning file in the current filter. |
| `Suppressed Values` | `#,##0` | 5,231 | Planning-file values suppressed by NHS England ('*'). 5,231 of 66,323 rows. |
| `Suppression Rate %` | `0.0%` | 7.9% | Share of planning-file values suppressed (7.9% overall). |
| `Breakdown Suppression Rate %` | `0.0%` | n/a (needs a single check, specialty or provider in context) | Share of oth-file values suppressed. |
| `Procedure Suppression Rate %` | `0.0%` | 0.0% | Share of proc-file values suppressed. |
| `Diagnosis Suppression Rate %` | `0.0%` | 0.1% | Share of diag-file values suppressed. |
| `Unmapped Provider Count` | `#,##0` | 421 | Providers with no NHS ODS region match (mostly independent sector sites, plus a few NHS bodies not in the ODS trust list). |
| `Unmapped NHS Provider Count` | `#,##0` | 3 | 3-character NHS provider codes with no ODS region match. |
| `Provider Table Value` | `#,##0` | n/a (needs one organisation and measure in context) | Value from the presentation provider table, for reconciliation with the planning file. |
| `Provider Table Difference` | `#,##0.0` | n/a (needs one organisation and measure in context) | Provider table minus planning file for the same organisation and measure. Mean and median waits differ by rounding. |
| `Gender Recorded %` | `0.0%` | 99.4% | Share of FCEs with a known gender. |
| `Age Recorded %` | `0.0%` | 98.7% | Age band FCEs as a share of all FCEs. |
| `IMD Recorded %` | `0.0%` | 97.1% | FCEs with an IMD decile (an English residence) as a share of England FCEs. |
| `Ethnicity Recorded %` | `0.0%` | 87.0% | FCEs with a stated ethnic category. |
| `Procedure Recorded %` | `0.0%` | 60.0% | Share of FCEs with a procedure. Low values are expected for medical admissions, so this is case mix as much as completeness. |
| `DQ Actual` | `#,0.##` | n/a (needs a single check, specialty or provider in context) | Actual value of the selected data quality check, computed from the model. Organisation filters are removed so checks always run against the full data (under RLS, organisation checks show what the user can see). |
| `DQ Expected` | `#,0.##` | n/a (needs a single check, specialty or provider in context) | Expected value of the selected check. |
| `DQ Difference` | `#,##0.00` | n/a (needs a single check, specialty or provider in context) | Actual minus expected. |
| `DQ Difference %` | `0.00%` | n/a (needs a single check, specialty or provider in context) | Relative difference. |
| `DQ Status` | `None` | n/a (needs a single check, specialty or provider in context) | PASS when the actual value is within tolerance of the expected value (exact for control totals, 0.5% for sums of rounded provider values). |
| `DQ Status Colour` | `None` | n/a (needs a single check, specialty or provider in context) | Conditional formatting colour for DQ Status (NHS green / emergency red). |
| `DQ Checks Passed` | `#,##0` | 26 | Number of data quality checks passing. |
| `DQ Checks Total` | `#,##0` | 26 | Number of data quality checks. |
| `DQ Checks Summary` | `None` | 26 of 26 checks pass | Text summary for the Data Quality page and Home footer. |

---

## Key Insights & Findings

The following insights are drawn from measures in the Power BI model and checked against its 26 control totals. All figures relate to England, financial year 2024/25.

---

### Insight 1 — One Trust Drives 38% of England's Longest Recorded Waits

Royal Devon University Healthcare NHS FT (RH8) recorded **27,640** admissions after waits of 18+ months: 38% of England's 72,587 and 88% of the South West's 31,415. Its mean decision-to-admit wait was **339 days**, against 22–138 days at the other 65 providers with 150,000 or more FCEs. Excluding RH8, the South West's 18+ month count falls to about 3,800, lower than any other region (5,620–9,160).

> **Implication:** A single provider this far outside the distribution warrants a data quality check (for example, how decision-to-admit dates are recorded) before it is read as a regional performance problem.

| Region | FCEs | Avg Wait (days) | 18m+ Waits |
|--------|------|-----------------|--------------|
| Midlands | 4,458,065 | 80.9 | 9,160 |
| NE & Yorkshire | 3,671,825 | 77.4 | 5,955 |
| London | 3,369,800 | **66.3** | 6,025 |
| South East | 3,193,025 | 81.9 | 6,030 |
| North West | 3,016,805 | 79.4 | 8,370 |
| East of England | 2,460,895 | 87.6 | 5,620 |
| **South West** | 2,385,115 | **125.8** | **31,415** |

*Wales (ORG_CODE Q99; Welsh providers, not an English commissioning region) appears as a REGION-level row in the source data and is excluded from regional comparisons.*

---

### Insight 2 — Emergency Admissions Follow a Consistent Deprivation Gradient

Emergency admissions rise steadily from the least to the most deprived decile: **832,523** in the most deprived 10% against **521,340** in the least deprived, a Deprivation Emergency Ratio of **1.60**. The most deprived decile also accounts for **5,501,922 bed days** against **3,580,534**, a gap of **1,921,388 bed days** (54% more). Figures are crude counts and are not age-standardised.

> **Implication:** The gradient supports focusing admission avoidance work on more deprived populations. Age-standardised rates would be needed to separate the association with deprivation from differences in age structure.

| IMD Decile | FCEs | Emergency Admissions | Bed Days |
|------------|------|---------------------|----------|
| Most deprived 10% | 2,457,589 | 832,523 | 5,501,922 |
| More deprived 10–20% | 2,300,041 | 735,929 | 5,090,735 |
| More deprived 20–30% | 2,245,227 | 681,027 | 5,375,858 |
| More deprived 30–40% | 2,225,333 | 660,283 | 4,756,658 |
| More deprived 40–50% | 2,204,574 | 642,752 | 4,824,792 |
| Less deprived 40–50% | 2,214,350 | 635,645 | 4,608,993 |
| Less deprived 30–40% | 2,147,008 | 608,432 | 4,289,480 |
| Less deprived 20–30% | 2,119,200 | 589,202 | 4,172,308 |
| Less deprived 10–20% | 2,069,656 | 570,623 | 3,922,045 |
| **Least deprived 10%** | 1,922,609 | 521,340 | 3,580,534 |

---

### Insight 3 — Day Case Rates Are High Where It Matters Most

Day case rates for high-volume elective procedures are high: lens prosthesis (OPCS-4 C75, cataract surgery) **99.4%** of 677,116 FCEs; OPCS-4 H22 **97.3%** of 463,743; OPCS-4 H25 **88.1%** of 173,219. The 38.4% figure across all FCEs reflects case mix, including emergency admissions, rather than day surgery performance.

> **Implication:** Day surgery performance should be judged procedure by procedure. Comparing providers on the same procedure shows where patients who could be treated as day cases are still staying overnight.

---

### Insight 4 — Cancer and Digestive Disorders are the Joint Largest Disease Burden

**Cancer (C00–D48)** accounts for **2,517,314 FAEs** and **Digestive (K00–K93)** for **2,513,714 FAEs** — together **27.2% of all 18,468,856 national admissions**. Each chapter alone exceeds Respiratory (1,105,324) and Circulatory (1,014,464) combined.

> **Implication:** Oncology and digestive services (including endoscopy) account for the largest share of admissions, which is relevant to capacity planning.

---

### Insight 5 — 40% of FCEs Have No Procedure — The Invisible Medical Burden

**9,017,535 FCEs** (40% of total) have no recorded OPCS-4 surgical procedure code. Spell length of stay is highly skewed: **mean 4.69 days** against a **median of 1 day**. The median reflects the large share of short-stay and day-case admissions, while a minority of long stays pulls the mean up.

> **Implication:** Much bed use sits in medical rather than surgical activity. General Internal Medicine (main specialty 300) alone has 3,265,887 FCEs, 8,643,068 bed days and 1,731,795 emergency admissions (18% of all bed days).

---

### Insight 6 — Female FCEs 21% Higher, Largely Explained by Maternity

**12,282,856 female FCEs** versus **10,125,067 male**: 2,157,789 more (54.5% of all FCEs, 54.8% of FCEs with a known gender). Maternity is a large part of the difference: there were **1,317,464 admissions** with a pregnancy or childbirth diagnosis (O00–O99). This extract has no gender-by-age breakdown, so the rest of the gap cannot be split further here.

> **Implication:** Compare male and female activity after excluding maternity before drawing conclusions about need.

---

### Insight 7 — Waiting List Admissions Outnumber Planned Admissions 2.78 to 1

Waiting list admissions outnumber planned admissions by 2.78 to 1 (**7,322,118** vs **2,638,492**). Planned admissions are a distinct admission type, typically patients booked for a set date for clinical reasons, so this ratio describes the mix of elective activity rather than a capacity gap.

> **Implication:** The ratio should not be used as a capacity measure. Waiting list pressure is better described by the wait band measures here and by RTT incomplete pathways data.

---

### Insight 8 — The 75+ Age Cohort is 27.5% of FCEs

**6,211,987 FCEs** for patients aged 75 and over represent **27.5% of total inpatient activity**. The **75–79 age band alone accounts for 2,276,417 FCEs**, the largest of the published HES age bands.

> **Implication:** Demand planning should account for the age profile of admissions, including Geriatric Medicine (main specialty 430). One year of data cannot show a trend.

---

### Insight 9 — 13% Ethnicity Data Gap Limits Equity Analysis

**13.0% of FCE records** have ethnicity coded as Not Stated or Not Known — approximately **2,929,044 FCEs** (1,973,824 Not Stated + 955,220 Not Known). This limits analysis of ethnic health inequalities, which matters for NHS England's **Core20PLUS5** approach (the most deprived 20% of the population, locally chosen PLUS groups, and five clinical areas).

> **Implication:** Ethnicity recording completeness is a data quality priority. This extract only has ethnicity for England as a whole, so provider-level recording rates would need record-level or provider-level data.

---

### Insight 10 — Mental Health Inpatient Demand is Largely Outside HES APC

Only **135,157 FAEs (0.7% of all admissions)** are recorded under ICD-10 F00–F99 (Mental & Behavioural Disorders). Most mental health inpatient care is reported through the Mental Health Services Data Set (MHSDS) rather than HES Admitted Patient Care, so this figure understates mental health inpatient demand.

> **Implication:** Analysis based on HES APC alone understates mental health inpatient demand; MHSDS data is needed for a complete picture.

---

## Report Design Guide

The 12 report pages are listed under [Power BI Report (PBIP)](#power-bi-report-pbip). Design choices:
- NHS Identity colours. Red is reserved for outliers and failures. Warm yellow and aqua are not used for small text (WCAG contrast).
- Every page has a header that states the definition in use. Every visible page has a Home button and a source footer; the drill-through page has a Back button.
- Every visual (charts, tables, cards and slicers) has alt text, and every slicer has a visible label.

### How the Model Prevents Common Errors

- **Organisation levels:** `_Org Level` / `_Org Value` read England, region or provider rows depending on the filter, so they are never summed together.
- **Wales (`Q99`)** is a REGION-level row but not an English commissioning region. It is flagged `is_wales` and filtered out of regional visuals.
- **Provider pages** are filtered to `org_level = "PROVIDER"`.
- **National breakdowns** (IMD, ethnicity, specialty) come from `fact_national_breakdown`, keyed by `category|code`, so the categories cannot mix.
- **Single financial year:** there is no date table or time intelligence. `REPORTING_PERIOD` is 2425 throughout.

---

## Data Quality Notes

| Issue | Affected Tables | Scale | Resolution |
|-------|----------------|-------|------------|
| NHS statistical suppression (`*`) | proc, pla, diag | 143 / 5,231 / 433 rows | Replaced with BLANK in Power Query — excluded from aggregation |
| Provider table wide format | provider-tab | All 50 columns unnamed | Named and unpivoted in Power Query; reconciled to the planning file |
| Ethnicity missing data | oth (ETHNICITY) | 13.0% of FCEs | Flagged via `Ethnicity Not Stated Rate %` measure |
| Mental health under-count | diag, pla | Structural | MHSDS supplementary data required |
| Single-year model | All tables | REPORTING_PERIOD = 2425 only | No date table; a second year would add a period dimension |
| No wait data for CHEC sites | pla (PROVIDER) | All 27 CHEC sites | Every wait band is 0 and no mean/median is published, so CHEC waits show blank rather than zero days |
| Providers with no ODS region | pla (PROVIDER) | 421 independent sector + 3 NHS codes (13Q, NY6, TAD) | Labelled 'Independent sector / unmapped' rather than guessed |
| Wales row in regional data | pla (REGION level) | 1 region (ORG_CODE Q99) | Excluded from regional comparisons — Welsh providers, not an English commissioning region |

Null rates are under 1% in most tables; the planning table is the exception, with 7.9% of values suppressed (*) by NHS England for small numbers.

---

## How to Use This Model

### Prerequisites
- Power BI Desktop (recent version with PBIP and TMDL support)
- Internet access to `raw.githubusercontent.com` (the data is read from this repository)

### Setup Steps

1. Clone the repository and open `powerbi/NHS_HES_Inpatient.pbip` in Power BI Desktop.
2. Select **Refresh**. When asked, choose **Anonymous** for `https://raw.githubusercontent.com/` and privacy level **Public**.
3. Open the **Data Quality** page and confirm "26 of 26 checks pass".
4. To test row-level security, go to Modeling > View as, tick **Other user** and enter one of the example addresses from `security_user_region`, and tick **Region Manager**.

To change the model or report as code, edit `powerbi/tools/build_model.py` or `build_report.py` and run them with Python 3. Then reopen the project, or use **Apply external changes** in Desktop.

### Publishing to Power BI Service
- In Desktop, select Home > Publish and choose the workspace.
- In the Service, open the semantic model settings. Set the data source credentials to Anonymous with privacy level Public, then turn on scheduled refresh. No gateway is needed.
- Under Security on the semantic model, map real users or groups to the `Region Manager` role, and replace the example rows in `security_user_region`.

---

## Limitations

- The data is NHS England's published HES aggregate extract, not record-level data, so analysis is limited to the breakdowns NHS England publishes.
- Elective wait measures describe completed waits (decision to admit to admission) for patients admitted during 2024/25. They do not measure the current waiting list; that requires RTT incomplete pathways data.
- NHS England suppresses small numbers (*) for confidentiality. Suppressed values are treated as nulls, which slightly understates totals at provider level.
- Deprivation and demographic comparisons use crude counts and are not age-standardised.
- Provider-level outliers (e.g. RH8 in Insight 1) may reflect recording practice rather than performance and should be checked against HES data quality notes.

---

## References

| Source | URL |
|--------|-----|
| NHS England HES Publications | https://digital.nhs.uk/data-and-information/publications/statistical/hospital-admitted-patient-care-activity |
| NHS Digital HES Overview | https://digital.nhs.uk/data-and-information/data-tools-and-services/data-services/hospital-episode-statistics |
| NHS Data Access Request Service (DARS) | https://digital.nhs.uk/services/data-access-request-service-dars |
| NHS England Open Statistics | https://www.england.nhs.uk/statistics/statistical-work-areas/hospital-activity/ |
| CORE20PLUS5 Framework | https://www.england.nhs.uk/about/equality/equality-hub/national-healthcare-inequalities-improvement-programme/core20plus5/ |
| ICD-10 Classification (WHO) | https://www.who.int/standards/classifications/classification-of-diseases |
| OPCS-4 Classification (NHS Classifications Browser) | https://classbrowser.nhs.uk/ |
| English Indices of Deprivation 2019 (IMD) | https://www.gov.uk/government/statistics/english-indices-of-deprivation-2019 |
| ONS Ethnicity Classifications | https://www.ons.gov.uk/methodology/classificationsandstandards/measuringequality/ethnicgroupnationalidentityandreligion |
| NHS RTT Waiting Times Policy | https://www.england.nhs.uk/rtt/ |
| Power BI DAX Reference | https://learn.microsoft.com/en-us/dax/ |
| Open Government Licence v3.0 | https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/ |

---

## Licence

The source NHS HES data is published under the **Open Government Licence v3.0** by NHS England.
This Power BI model, DAX measures, data dictionary and analysis are produced for analytical and educational purposes.

---

*Last updated: December 2026 | Figures checked against the refreshed Power BI model (26 of 26 control totals pass) | All figures relate to England, Financial Year 2024/25*
