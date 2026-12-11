# NHS HES Inpatient Admissions Analytics: T-SQL Code Reference

> **Hospital Episode Statistics · Admitted Patient Care · England · FY 2024/25**
>
> This file has 30 commented T-SQL blocks. They reproduce the headline figures of the Power BI
> semantic model in SQL Server, and add analyses the model does not have (each block says which).
> Blocks 2 to 30 read the staging views that Block 1 creates, so run Block 1 first.
>
> **Tables** (Block 0 creates them; load each CSV from `data/` into the matching table):
> - `dbo.HES_Planning`   ← hosp-epis-stat-admi-pla-2024-25.csv (England, region and provider rows)
> - `dbo.HES_Other`      ← hosp-epis-stat-admi-oth-2024-25.csv (national breakdowns)
> - `dbo.HES_Procedures` ← hosp-epis-stat-admi-proc-2024-25.csv
> - `dbo.HES_Diagnoses`  ← hosp-epis-stat-admi-diag-2024-25.csv
>
> The provider tab file (`hosp-epis-stat-admi-hosp-provider-2024-25-tab.csv`) is a wide
> presentation table with multi-row headers, so it is not loaded here. The Power BI model uses it
> only for a reconciliation check.
>
> **Suppression:** NHS England replaces small counts with `*`. The value columns are loaded as
> NVARCHAR, and the staging views convert them with `TRY_CAST(... AS DECIMAL(18,4))`, so a
> suppressed cell becomes NULL (the same as BLANK in DAX). Queries read the numeric columns only.
>
> **Wait bands:** the HES wait bands count elective admissions in the year by how long the patient
> had waited (decision to admit to admission). They are completed waits, not the waiting list, and
> they are not referral to treatment (RTT) times.
>
> **How this file was tested:** every block was run against the five CSVs in `data/`. The blocks
> were translated from T-SQL to DuckDB with sqlglot, and the figures in the comments are the
> results. They match the Power BI model's DAX results. The test did not use SQL Server itself.
>
> **NHS data source:** https://digital.nhs.uk/data-and-information/publications/statistical/hospital-admitted-patient-care-activity
> **Licence:** Open Government Licence v3.0

---

## Table of Contents

| # | Section | Key figure |
|---|---------|-------------|
| 0 | [Tables and Load](#0--tables-and-load) | Create tables, BULK INSERT the CSVs |
| 1 | [Schema & Staging Views](#1--schema--staging-views) | Suppression handled once, in the views |
| 2 | [National Headline KPIs](#2--national-headline-kpis) | 22,555,615 FCEs · day case rate 38.4% |
| 3 | [Admission Type Breakdown](#3--admission-type-breakdown) | Waiting list to planned ratio 2.78 |
| 4 | [Emergency & Urgent Care](#4--emergency--urgent-care) | Emergency rate 35.8% · 6.61M emergency FAEs |
| 5 | [Elective Waiting Times](#5--elective-waiting-times) | Mean 83.6 days vs median 34 days (2.46×) |
| 6 | [Wait Band Distribution](#6--wait-band-distribution) | 72,587 admissions after waits of 18m+ |
| 7 | [Regional Benchmarking](#7--regional-benchmarking) | South West mean wait 125.8 days vs London 66.3 |
| 8 | [18m+ Waits by Region](#8--18m-waits-by-region) | South West = 43.3% of England's 18m+ waits |
| 9 | [18m+ What-if Scenario](#9--18m-what-if-scenario) | Same calculation as the model's what-if slider |
| 10 | [IMD Deprivation Gradient](#10--imd-deprivation-gradient) | Emergency rate 42.0% most deprived vs 32.6% least |
| 11 | [Deprivation Inequality Gap](#11--deprivation-inequality-gap) | Emergency ratio 1.60 · bed day gap 1.92M |
| 12 | [Ethnicity Breakdown](#12--ethnicity-breakdown) | FCEs and emergency rate by broad group |
| 13 | [Ethnicity Data Quality](#13--ethnicity-data-quality) | 13.0% not stated or not known |
| 14 | [Age Band Distribution](#14--age-band-distribution) | 75–79 is the largest single age band |
| 15 | [Gender Analysis](#15--gender-analysis) | 54.8% female (of known gender) |
| 16 | [ICD-10 Diagnosis Chapter Ranking](#16--icd-10-diagnosis-chapter-ranking) | Neoplasms + digestive = 27.2% of FAEs |
| 17 | [No Procedure FCEs](#17--no-procedure-fces) | 9.02M FCEs (40.0%) with no procedure |
| 18 | [Top OPCS-4 Procedures](#18--top-opcs-4-procedures) | Highest-volume 4-character procedures |
| 19 | [Procedure Chapter Summary](#19--procedure-chapter-summary) | Chapter X (miscellaneous) is the largest |
| 20 | [Specialty Demand Analysis](#20--specialty-demand-analysis) | General medicine: 3.27M FCEs, 1.73M emergencies |
| 21 | [Provider Benchmarking Scorecard](#21--provider-benchmarking-scorecard) | 573 providers with a published FCE count |
| 22 | [Composite KPIs](#22--composite-kpis) | Ratios in one query |
| 23 | [Deprivation FCE Uplift](#23--deprivation-fce-uplift) | 27.8% more FCEs, most vs least deprived |
| 24 | [Length of Stay Analysis](#24--length-of-stay-analysis) | Mean 4.69 days vs median 1 day |
| 25 | [Day Case Sensitivity](#25--day-case-sensitivity) | Bed days released per extra point of day cases |
| 26 | [Mental Health in HES APC](#26--mental-health-in-hes-apc) | 0.73% of FAEs (most activity is in MHSDS) |
| 27 | [Patients Aged 75+](#27--patients-aged-75) | 6,211,987 FCEs (27.5%) |
| 28 | [Year-on-Year Trend Framework](#28--year-on-year-trend-framework) | Ready for more years of data |
| 29 | [Data Quality Report](#29--data-quality-report) | Suppression rates for the four tables |
| 30 | [Executive Summary Procedure](#30--executive-summary-stored-procedure) | One stored procedure, four result sets |

---

## 0 — Tables and Load

```sql
/* ============================================================================
   BLOCK 0 — CREATE THE RAW TABLES AND LOAD THE CSV FILES
   ============================================================================
   Purpose  : Creates the four raw tables with the same columns as the CSVs.
              Value columns are NVARCHAR because they contain '*' (suppressed).
              Run once. Change C:\HES\ to the folder that holds the CSVs.
              FORMAT = 'CSV' needs SQL Server 2017 or later; it handles the
              quoted organisation names that contain commas.
   ============================================================================ */

CREATE TABLE dbo.HES_Planning (
    UID               INT            NOT NULL,
    ORG_LEVEL         NVARCHAR(20)   NOT NULL,   -- ENGLAND, REGION, PROVIDER
    REPORTING_PERIOD  INT            NOT NULL,   -- 2425 = FY 2024/25
    ORG_CODE          NVARCHAR(10)   NOT NULL,
    ORG_DESCRIPTION   NVARCHAR(200)  NOT NULL,
    MEASURE_TYPE      NVARCHAR(100)  NOT NULL,
    MEASURE           NVARCHAR(100)  NOT NULL,
    MEASURE_VALUE     NVARCHAR(50)   NULL,       -- '*' = suppressed
    Table_Order       INT            NULL,
    Level_Order       INT            NULL
);

CREATE TABLE dbo.HES_Other (
    UID               INT            NOT NULL,
    Code              NVARCHAR(100)  NOT NULL,
    Category          NVARCHAR(50)   NOT NULL,   -- CAUSE_3, ETHNICITY, IMD_Decile, MAINSPEF, TRETSPEF
    Measure           NVARCHAR(100)  NOT NULL,
    Measure_Value     NVARCHAR(50)   NULL
);

CREATE TABLE dbo.HES_Procedures (
    UID               INT            NOT NULL,
    Code              NVARCHAR(20)   NOT NULL,   -- OPCS-4 code; '-' = no procedure
    Category          NVARCHAR(50)   NOT NULL,   -- OPERTN_3_01, OPERTN_4_01
    Measure           NVARCHAR(100)  NOT NULL,
    [Measure Value]   NVARCHAR(50)   NULL
);

CREATE TABLE dbo.HES_Diagnoses (
    UID               INT            NOT NULL,
    Code              NVARCHAR(20)   NOT NULL,   -- ICD-10 code
    Category          NVARCHAR(50)   NOT NULL,   -- DIAG_3_01, DIAG_4_01
    Attribute         NVARCHAR(100)  NOT NULL,
    [Value]           NVARCHAR(50)   NULL
);
GO

BULK INSERT dbo.HES_Planning   FROM 'C:\HES\hosp-epis-stat-admi-pla-2024-25.csv'
    WITH (FORMAT = 'CSV', FIRSTROW = 2, FIELDQUOTE = '"', ROWTERMINATOR = '0x0a', TABLOCK);
BULK INSERT dbo.HES_Other      FROM 'C:\HES\hosp-epis-stat-admi-oth-2024-25.csv'
    WITH (FORMAT = 'CSV', FIRSTROW = 2, FIELDQUOTE = '"', ROWTERMINATOR = '0x0a', TABLOCK);
BULK INSERT dbo.HES_Procedures FROM 'C:\HES\hosp-epis-stat-admi-proc-2024-25.csv'
    WITH (FORMAT = 'CSV', FIRSTROW = 2, FIELDQUOTE = '"', ROWTERMINATOR = '0x0a', TABLOCK);
BULK INSERT dbo.HES_Diagnoses  FROM 'C:\HES\hosp-epis-stat-admi-diag-2024-25.csv'
    WITH (FORMAT = 'CSV', FIRSTROW = 2, FIELDQUOTE = '"', ROWTERMINATOR = '0x0a', TABLOCK);
GO
-- Expected row counts: Planning 66,323 · Other 27,969 · Procedures 369,250 · Diagnoses 508,002
```

---

## 1 — Schema & Staging Views

```sql
/* ============================================================================
   BLOCK 1.1 — CREATE HES SCHEMA
   ============================================================================
   Purpose : Creates a 'HES' schema for the views and the stored procedure,
             kept apart from the raw dbo tables. Run once.
   ============================================================================ */

IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = 'HES')
    EXEC('CREATE SCHEMA HES');
GO


/* ============================================================================
   BLOCK 1.2 — HES.vw_Planning
   ============================================================================
   Purpose  : Converts MEASURE_VALUE to DECIMAL once. Suppressed '*' cells
              become NULL, so SUM and MAX skip them (like BLANK in DAX).
              Adds the financial year label and organisation level flags.
              IS_REGION covers the seven NHS England commissioning regions
              only; Wales (Q99) is published at region level but is not an
              English region, so it gets its own flag. The Power BI report
              excludes Wales from regional comparisons in the same way.

   DAX equivalent : the _Org Level / _Org Value helper measures, which stop
                    England, region and provider rows being added together.
   ============================================================================ */

CREATE OR ALTER VIEW HES.vw_Planning AS
SELECT
    UID,
    ORG_LEVEL,
    REPORTING_PERIOD,
    ORG_CODE,
    ORG_DESCRIPTION,
    MEASURE_TYPE,
    MEASURE,
    MEASURE_VALUE                                        AS MEASURE_VALUE_RAW,

    -- Safe numeric cast: '*' and any other non-numeric text become NULL
    TRY_CAST(MEASURE_VALUE AS DECIMAL(18,4))             AS MEASURE_VALUE_NUM,

    -- Financial year label: 2425 -> '2024/25'
    CONCAT(
        '20', LEFT(CAST(REPORTING_PERIOD AS VARCHAR(4)), 2),
        '/', RIGHT(CAST(REPORTING_PERIOD AS VARCHAR(4)), 2)
    )                                                    AS NHS_FINANCIAL_YEAR,

    -- Organisation level flags
    CASE WHEN ORG_LEVEL = 'ENGLAND'                      THEN 1 ELSE 0 END AS IS_ENGLAND,
    CASE WHEN ORG_LEVEL = 'REGION' AND ORG_CODE <> 'Q99' THEN 1 ELSE 0 END AS IS_REGION,
    CASE WHEN ORG_LEVEL = 'REGION' AND ORG_CODE =  'Q99' THEN 1 ELSE 0 END AS IS_WALES,
    CASE WHEN ORG_LEVEL = 'PROVIDER'                     THEN 1 ELSE 0 END AS IS_PROVIDER,

    -- Measure category, from the publication's own MEASURE_TYPE column
    CASE MEASURE_TYPE
        WHEN 'Summary'                        THEN 'Activity and admission method'
        WHEN 'Time Waited LOS'                THEN 'Waits and length of stay'
        WHEN 'FCE patient age'                THEN 'Age band'
        WHEN 'FAE primary diagnosis chapter'  THEN 'Diagnosis chapter'
        WHEN 'FCE procedure'                  THEN 'Procedure group'
        WHEN 'FCE main specialty consultant'  THEN 'Main specialty'
        WHEN 'FAE first external cause code'  THEN 'External cause'
        ELSE MEASURE_TYPE
    END                                                  AS MEASURE_CATEGORY

FROM dbo.HES_Planning;
GO


/* ============================================================================
   BLOCK 1.3 — HES.vw_Other  (numeric value, IMD sort order, ethnic group)
   ============================================================================
   Purpose  : Adds Measure_Value_Num (TRY_CAST), IMD_SORT_ORDER and
              ETHNIC_GROUP_BROAD. The Power BI model holds the same
              attributes in the dim_imd_decile and dim_ethnicity tables.

   Why sort order matters: without it, deciles sort alphabetically
              ('Least deprived 10%' first, 'Most deprived 10%' last, with the
              'More deprived' bands in between).
   ============================================================================ */

CREATE OR ALTER VIEW HES.vw_Other AS
SELECT
    UID,
    Code,
    Category,
    Measure,
    Measure_Value                                        AS Measure_Value_Raw,
    TRY_CAST(Measure_Value AS DECIMAL(18,4))             AS Measure_Value_Num,

    -- IMD decile sort order: 1 = most deprived, 10 = least deprived
    CASE Code
        WHEN 'Most deprived 10%'    THEN 1
        WHEN 'More deprived 10-20%' THEN 2
        WHEN 'More deprived 20-30%' THEN 3
        WHEN 'More deprived 30-40%' THEN 4
        WHEN 'More deprived 40-50%' THEN 5
        WHEN 'Less deprived 40-50%' THEN 6
        WHEN 'Less deprived 30-40%' THEN 7
        WHEN 'Less deprived 20-30%' THEN 8
        WHEN 'Less deprived 10-20%' THEN 9
        WHEN 'Least deprived 10%'   THEN 10
        ELSE 99
    END                                                  AS IMD_SORT_ORDER,

    -- Broad ethnic group (ONS 2001 categories as published in HES)
    CASE
        WHEN Code IN ('British (White)','Irish (White)',
                      'Any other White background')               THEN 'White'
        WHEN Code IN ('White and Black Caribbean (Mixed)',
                      'White and Black African (Mixed)',
                      'White and Asian (Mixed)',
                      'Any other Mixed background')               THEN 'Mixed'
        WHEN Code IN ('Indian (Asian or Asian British)',
                      'Pakistani (Asian or Asian British)',
                      'Bangladeshi (Asian or Asian British)',
                      'Any other Asian background')               THEN 'Asian'
        WHEN Code IN ('Caribbean (Black or Black British)',
                      'African (Black or Black British)',
                      'Any other Black background')               THEN 'Black'
        WHEN Code  =  'Chinese (other ethnic group)'              THEN 'Chinese'
        WHEN Code  =  'Any other ethnic group'                    THEN 'Other'
        WHEN Code IN ('Not stated','Not known')                   THEN 'Unknown'
        ELSE 'N/A'
    END                                                  AS ETHNIC_GROUP_BROAD,

    -- Ethnic minority flag: known ethnicity outside the White groups
    CASE
        WHEN Category = 'ETHNICITY'
         AND Code NOT IN ('British (White)','Irish (White)',
                          'Any other White background',
                          'Not stated','Not known')
        THEN 1 ELSE 0
    END                                                  AS IS_ETHNIC_MINORITY

FROM dbo.HES_Other;
GO


/* ============================================================================
   BLOCK 1.4 — HES.vw_Procedures and HES.vw_Diagnoses
   ============================================================================
   Purpose  : Numeric value columns for the procedure and diagnosis tables
              (143 and 433 suppressed cells respectively).
   ============================================================================ */

CREATE OR ALTER VIEW HES.vw_Procedures AS
SELECT
    UID, Code, Category, Measure,
    [Measure Value]                                      AS Measure_Value_Raw,
    TRY_CAST([Measure Value] AS DECIMAL(18,4))           AS Measure_Value_Num
FROM dbo.HES_Procedures;
GO

CREATE OR ALTER VIEW HES.vw_Diagnoses AS
SELECT
    UID, Code, Category, Attribute AS Measure,
    [Value]                                              AS Measure_Value_Raw,
    TRY_CAST([Value] AS DECIMAL(18,4))                   AS Measure_Value_Num
FROM dbo.HES_Diagnoses;
GO
```

---

## 2 — National Headline KPIs

```sql
/* ============================================================================
   BLOCK 2 — NATIONAL HEADLINE KPIs (England level)
   ============================================================================
   Purpose  : One row of England totals for FY 2024/25, for KPI cards.

   Insight  : Day case rate is 38.4% of all FCEs. This includes emergencies,
              so it reflects case mix. Do not compare it with procedure-level
              day surgery targets (such as 80% to 85% for specific operations).

   Power BI measures : Total FCEs, Total FAEs, FCEs per FAE, Total Bed Days,
                       Day Case FCEs, Ordinary FCEs, Day Case Rate %,
                       Bed Days per FCE, Provider Count
   ============================================================================ */

SELECT
    SUM(CASE WHEN MEASURE = 'FCE_SUM'      THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Total_FCEs,                    -- 22,555,615

    SUM(CASE WHEN MEASURE = 'FAE_SUM'      THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Total_FAEs,                    -- 18,468,856

    -- FCEs per FAE: above 1 because one admission can have several episodes
    ROUND(
        SUM(CASE WHEN MEASURE = 'FCE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END) /
        NULLIF(SUM(CASE WHEN MEASURE = 'FAE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    2) AS FCEs_per_FAE,                   -- 1.22

    SUM(CASE WHEN MEASURE = 'FCE_BED_DAYS' THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Total_Bed_Days,                -- 48,360,197

    SUM(CASE WHEN MEASURE = 'FCE_DAY'      THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Day_Case_FCEs,                 -- 8,661,338

    SUM(CASE WHEN MEASURE = 'FCE_ORDINARY' THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Ordinary_FCEs,                 -- 13,894,277

    ROUND(
        SUM(CASE WHEN MEASURE = 'FCE_DAY' THEN MEASURE_VALUE_NUM ELSE 0 END) * 100.0 /
        NULLIF(SUM(CASE WHEN MEASURE = 'FCE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    1) AS Day_Case_Rate_Pct,              -- 38.4

    ROUND(
        SUM(CASE WHEN MEASURE = 'FCE_BED_DAYS' THEN MEASURE_VALUE_NUM ELSE 0 END) /
        NULLIF(SUM(CASE WHEN MEASURE = 'FCE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    2) AS Bed_Days_per_FCE,               -- 2.14

    ROUND(
        SUM(CASE WHEN MEASURE = 'FCE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END) /
        NULLIF(SUM(CASE WHEN MEASURE = 'FCE_BED_DAYS' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    3) AS FCEs_per_Bed_Day,               -- 0.466

    -- Providers with a published (not suppressed) FCE count. Provider rows are
    -- not in the England row set, so this needs its own subquery.
    (SELECT COUNT(DISTINCT ORG_CODE)
       FROM HES.vw_Planning
      WHERE IS_PROVIDER = 1
        AND MEASURE = 'FCE_SUM'
        AND MEASURE_VALUE_NUM IS NOT NULL
        AND REPORTING_PERIOD = 2425)
        AS Provider_Count                 -- 573

FROM HES.vw_Planning
WHERE IS_ENGLAND = 1
  AND REPORTING_PERIOD = 2425;            -- FY 2024/25
```

---

## 3 — Admission Type Breakdown

```sql
/* ============================================================================
   BLOCK 3 — ADMISSION TYPE BREAKDOWN
   ============================================================================
   Purpose  : Splits FAEs into the four admission methods and gives the
              waiting list to planned admission ratio.

   Insight  : 2.78 waiting list admissions for every planned admission.
              Planned admissions are a separate admission method (for example
              a booked repeat procedure), not spare capacity, so the ratio
              describes the mix of elective work. It does not measure demand
              against capacity.

   Power BI measures : Emergency Admissions, Waiting List Admissions,
                       Planned Admissions, Other Admissions, Emergency Rate %,
                       Waiting List to Planned Admission Ratio
   ============================================================================ */

SELECT
    SUM(CASE WHEN MEASURE = 'FAE_SUM'           THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Total_FAEs,                   -- 18,468,856

    SUM(CASE WHEN MEASURE = 'FAE_EMERGENCY_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Emergency_FAEs,               -- 6,614,976

    SUM(CASE WHEN MEASURE = 'FAE_WAITLIST_SUM'  THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS WaitingList_FAEs,             -- 7,322,118

    SUM(CASE WHEN MEASURE = 'FAE_PLANNED_SUM'   THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Planned_FAEs,                 -- 2,638,492

    SUM(CASE WHEN MEASURE = 'FAE_OTHER_SUM'     THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Other_FAEs,                   -- 1,893,270

    ROUND(SUM(CASE WHEN MEASURE = 'FAE_EMERGENCY_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
          * 100.0 / NULLIF(SUM(CASE WHEN MEASURE = 'FAE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    1) AS Emergency_Pct,                 -- 35.8

    ROUND(SUM(CASE WHEN MEASURE = 'FAE_WAITLIST_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
          * 100.0 / NULLIF(SUM(CASE WHEN MEASURE = 'FAE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    1) AS WaitingList_Pct,               -- 39.6

    ROUND(SUM(CASE WHEN MEASURE = 'FAE_PLANNED_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
          * 100.0 / NULLIF(SUM(CASE WHEN MEASURE = 'FAE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    1) AS Planned_Pct,                   -- 14.3

    ROUND(SUM(CASE WHEN MEASURE = 'FAE_OTHER_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
          * 100.0 / NULLIF(SUM(CASE WHEN MEASURE = 'FAE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    1) AS Other_Pct,                     -- 10.3

    ROUND(
        SUM(CASE WHEN MEASURE = 'FAE_WAITLIST_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END) /
        NULLIF(SUM(CASE WHEN MEASURE = 'FAE_PLANNED_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    2) AS WaitingList_to_Planned_Ratio   -- 2.78

FROM HES.vw_Planning
WHERE IS_ENGLAND = 1
  AND REPORTING_PERIOD = 2425;
```

---

## 4 — Emergency & Urgent Care

```sql
/* ============================================================================
   BLOCK 4 — EMERGENCY & URGENT CARE METRICS
   ============================================================================
   Purpose  : Emergency indicators for England and for the seven regions.

   Insight  : 35.8% of admissions are emergencies, or 29.3 per 100 FCEs.
              Regional emergency rates range from 29.3% (London) to 38.3%
              (Midlands). The RAG bands in the regional query are illustrative
              local thresholds around the England rate, not national standards.

   Power BI measures : Emergency Admissions, Emergency Rate %,
                       Emergency Admissions per 100 FCEs,
                       Zero Bed Day Emergency Spells
   ============================================================================ */

-- England-level emergency summary
SELECT
    SUM(CASE WHEN MEASURE = 'FAE_EMERGENCY_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Emergency_Admissions,         -- 6,614,976

    ROUND(
        SUM(CASE WHEN MEASURE = 'FAE_EMERGENCY_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
        * 100.0 /
        NULLIF(SUM(CASE WHEN MEASURE = 'FAE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    1) AS Emergency_Rate_Pct,            -- 35.8

    -- Emergency FAEs per 100 FCEs (no national threshold; for comparison only)
    ROUND(
        SUM(CASE WHEN MEASURE = 'FAE_EMERGENCY_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
        * 100.0 /
        NULLIF(SUM(CASE WHEN MEASURE = 'FCE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    1) AS Emergency_per_100_FCEs,        -- 29.3

    -- Emergency spells with zero bed days that are not day cases
    -- (for example same-day emergency care discharges)
    SUM(CASE WHEN MEASURE = 'SES_EMERGENCY_NDC_ZEPIDUR' THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Zero_Bed_Day_Emergency_Spells -- 2,430,157

FROM HES.vw_Planning
WHERE IS_ENGLAND = 1
  AND REPORTING_PERIOD = 2425;


-- Regional emergency rate comparison with an illustrative RAG flag
SELECT
    ORG_DESCRIPTION                                                  AS Region,
    SUM(CASE WHEN MEASURE = 'FCE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Total_FCEs,
    SUM(CASE WHEN MEASURE = 'FAE_EMERGENCY_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Emergency_FAEs,

    ROUND(
        SUM(CASE WHEN MEASURE = 'FAE_EMERGENCY_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
        * 100.0 /
        NULLIF(SUM(CASE WHEN MEASURE = 'FAE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    1) AS Emergency_Rate_Pct,

    -- Illustrative bands around the England rate (35.8%)
    CASE
        WHEN SUM(CASE WHEN MEASURE = 'FAE_EMERGENCY_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
             * 100.0 /
             NULLIF(SUM(CASE WHEN MEASURE = 'FAE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0) > 38
        THEN 'RED: above 38%'
        WHEN SUM(CASE WHEN MEASURE = 'FAE_EMERGENCY_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
             * 100.0 /
             NULLIF(SUM(CASE WHEN MEASURE = 'FAE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0) > 35.8
        THEN 'AMBER: above England'
        ELSE 'GREEN: at or below England'
    END AS Emergency_RAG

FROM HES.vw_Planning
WHERE IS_REGION = 1                       -- seven NHS England regions, Wales excluded
  AND REPORTING_PERIOD = 2425
GROUP BY ORG_DESCRIPTION
ORDER BY Emergency_Rate_Pct DESC;
-- Highest: Midlands 38.3% and South East 38.1% (RED) · lowest: London 29.3%
```

---

## 5 — Elective Waiting Times

```sql
/* ============================================================================
   BLOCK 5 — ELECTIVE WAITING TIME STATISTICS (England and regions)
   ============================================================================
   Purpose  : Mean and median elective wait (decision to admit to admission)
              and length of stay. The mean to median gap shows the skew from
              a minority of very long waits.

   Insight  : England mean 83.6 days vs median 34 days (2.46×). Half of
              patients were admitted within about 5 weeks of the decision to
              admit; a long tail raises the mean. South West mean 125.8 days
              is 90% above London (66.3 days).

   Power BI measures : Mean Elective Wait (Days), Median Elective Wait (Days),
                       Mean Length of Stay (Days)
   Note : The published regional means are used as they are. The Power BI
          measure computes the same England figure (83.58) as a weighted mean
          across organisations.
   ============================================================================ */

-- England-level wait and length of stay
SELECT
    MAX(CASE WHEN MEASURE = 'ELECDUR_CALC_Mean'   THEN MEASURE_VALUE_NUM END)
        AS Mean_Elective_Wait_Days,      -- 83.58

    MAX(CASE WHEN MEASURE = 'ELECDUR_CALC_Median' THEN MEASURE_VALUE_NUM END)
        AS Median_Elective_Wait_Days,    -- 34

    ROUND(
        MAX(CASE WHEN MEASURE = 'ELECDUR_CALC_Mean'   THEN MEASURE_VALUE_NUM END) /
        NULLIF(MAX(CASE WHEN MEASURE = 'ELECDUR_CALC_Median' THEN MEASURE_VALUE_NUM END), 0),
    2) AS Mean_To_Median_Ratio,          -- 2.46

    MAX(CASE WHEN MEASURE = 'SPELDUR_CALC_Mean'   THEN MEASURE_VALUE_NUM END)
        AS Mean_LOS_Days,                -- 4.69

    MAX(CASE WHEN MEASURE = 'SPELDUR_CALC_Median' THEN MEASURE_VALUE_NUM END)
        AS Median_LOS_Days               -- 1

FROM HES.vw_Planning
WHERE IS_ENGLAND = 1
  AND REPORTING_PERIOD = 2425;


-- Regional wait league table with variance from the England mean
WITH England AS (
    SELECT MAX(CASE WHEN MEASURE = 'ELECDUR_CALC_Mean' THEN MEASURE_VALUE_NUM END) AS Eng_Mean
    FROM HES.vw_Planning
    WHERE IS_ENGLAND = 1 AND REPORTING_PERIOD = 2425
),
Regions AS (
    SELECT
        ORG_DESCRIPTION                                                   AS Region,
        MAX(CASE WHEN MEASURE = 'ELECDUR_CALC_Mean'   THEN MEASURE_VALUE_NUM END) AS Mean_Wait_Days,
        MAX(CASE WHEN MEASURE = 'ELECDUR_CALC_Median' THEN MEASURE_VALUE_NUM END) AS Median_Wait_Days,
        MAX(CASE WHEN MEASURE = 'SPELDUR_CALC_Mean'   THEN MEASURE_VALUE_NUM END) AS Mean_LOS_Days,
        SUM(CASE WHEN MEASURE = 'FCE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)      AS Total_FCEs
    FROM HES.vw_Planning
    WHERE IS_REGION = 1
      AND REPORTING_PERIOD = 2425
    GROUP BY ORG_DESCRIPTION
)
SELECT
    r.Region,
    ROUND(r.Mean_Wait_Days, 1)                                    AS Mean_Wait_Days,
    r.Median_Wait_Days,
    ROUND(r.Mean_LOS_Days, 2)                                     AS Mean_LOS_Days,
    ROUND(r.Mean_Wait_Days - e.Eng_Mean, 1)                       AS Days_Above_England_Mean,
    ROUND((r.Mean_Wait_Days - e.Eng_Mean) * 100.0 / e.Eng_Mean, 1) AS Pct_Variance_From_England,

    -- Mean wait compared with 126 days (18 weeks). This is a comparison point
    -- only: the RTT standard measures referral to treatment for the waiting
    -- list, while these are completed waits from decision to admit.
    CASE
        WHEN r.Mean_Wait_Days > 126        THEN 'Mean above 126 days'
        WHEN r.Mean_Wait_Days > e.Eng_Mean THEN 'Above England mean'
        ELSE 'At or below England mean'
    END                                                           AS Wait_Status,
    r.Total_FCEs
FROM Regions r
CROSS JOIN England e
ORDER BY r.Mean_Wait_Days DESC;
-- Expected: South West 125.8 at the top, London 66.3 at the bottom
```

---

## 6 — Wait Band Distribution

```sql
/* ============================================================================
   BLOCK 6 — NATIONAL WAIT BAND DISTRIBUTION
   ============================================================================
   Purpose  : The eight wait bands for England, the 6 month plus total, and
              a weighted long-wait severity score.

   Insight  : 72,587 elective admissions came after a wait of 18 months or
              more: 9.3% of the 779,609 admissions that waited 6 months or
              more, and 1.2% of all 6,096,562 admissions with a recorded wait.

   Severity score (SQL only; not a model measure):
              (18m+ × 3 + 12-18m × 2 + 6-12m × 1) ÷ admissions with a recorded
              wait. England = 0.181. Use it to compare regions or years; it has
              no external benchmark.

   Power BI measures : Waited Under 1 Month ... Waited 18 Months Plus,
                       Long Waits 6 Months Plus,
                       Waited 18 Months Plus % of Long Waits,
                       Elective Admissions with Recorded Wait
   ============================================================================ */

WITH WaitBands AS (
    SELECT
        SUM(CASE WHEN MEASURE = 'UNDER_1MONTH_Sum'   THEN MEASURE_VALUE_NUM ELSE 0 END) AS Under_1m,
        SUM(CASE WHEN MEASURE = 'MONTHS1_2_Sum'      THEN MEASURE_VALUE_NUM ELSE 0 END) AS M1_2,
        SUM(CASE WHEN MEASURE = 'MONTHS2_3_Sum'      THEN MEASURE_VALUE_NUM ELSE 0 END) AS M2_3,
        SUM(CASE WHEN MEASURE = 'MONTHS3_6_Sum'      THEN MEASURE_VALUE_NUM ELSE 0 END) AS M3_6,
        SUM(CASE WHEN MEASURE = 'MONTHS6_9_Sum'      THEN MEASURE_VALUE_NUM ELSE 0 END) AS M6_9,
        SUM(CASE WHEN MEASURE = 'MONTHS9_12_Sum'     THEN MEASURE_VALUE_NUM ELSE 0 END) AS M9_12,
        SUM(CASE WHEN MEASURE = 'MONTHS12_18_Sum'    THEN MEASURE_VALUE_NUM ELSE 0 END) AS M12_18,
        SUM(CASE WHEN MEASURE = 'MONTHS18_ABOVE_Sum' THEN MEASURE_VALUE_NUM ELSE 0 END) AS M18_Plus
    FROM HES.vw_Planning
    WHERE IS_ENGLAND = 1
      AND REPORTING_PERIOD = 2425
)
SELECT
    Under_1m                             AS Waited_Under_1_Month,     -- 2,857,425
    M1_2 + M2_3                          AS Waited_1_to_3_Months,     -- 1,730,742
    M3_6                                 AS Waited_3_to_6_Months,     -- 728,786
    M6_9 + M9_12                         AS Waited_6_to_12_Months,    -- 528,533
    M12_18                               AS Waited_12_to_18_Months,   -- 178,489
    M18_Plus                             AS Waited_18_Months_Plus,    -- 72,587

    M6_9 + M9_12 + M12_18 + M18_Plus    AS Long_Waits_6_Months_Plus, -- 779,609

    ROUND(M18_Plus * 100.0 /
          NULLIF(M6_9 + M9_12 + M12_18 + M18_Plus, 0), 1)
                                         AS Pct_18m_Of_6m_Plus,       -- 9.3

    Under_1m + M1_2 + M2_3 + M3_6 + M6_9 + M9_12 + M12_18 + M18_Plus
                                         AS Admissions_With_Recorded_Wait, -- 6,096,562

    ROUND(
        ((M18_Plus * 3) + (M12_18 * 2) + ((M6_9 + M9_12) * 1)) * 1.0 /
        NULLIF(Under_1m + M1_2 + M2_3 + M3_6 + M6_9 + M9_12 + M12_18 + M18_Plus, 0),
    3) AS Long_Wait_Severity_Score       -- 0.181

FROM WaitBands;
```

---

## 7 — Regional Benchmarking

```sql
/* ============================================================================
   BLOCK 7 — REGIONAL SCORECARD
   ============================================================================
   Purpose  : One row per NHS England region: activity, day cases, emergency
              pressure, waits and long waits. Wales is excluded.

   Insight  : Midlands has the most activity (4.46M FCEs) and the highest
              emergency rate (38.3%). South West has the longest mean wait
              (125.8 days) and the most 18m+ waits (31,415). London has the
              shortest mean wait (66.3 days), the lowest emergency rate (29.3%)
              and the highest day case rate (40.5%).

   Power BI page : Regional Benchmarking
   ============================================================================ */

WITH England AS (
    SELECT SUM(CASE WHEN MEASURE = 'MONTHS18_ABOVE_Sum' THEN MEASURE_VALUE_NUM ELSE 0 END) AS Eng_18m
    FROM HES.vw_Planning
    WHERE IS_ENGLAND = 1 AND REPORTING_PERIOD = 2425
)
SELECT
    p.ORG_DESCRIPTION                                                AS Region,
    p.ORG_CODE                                                       AS Region_Code,

    -- Activity
    SUM(CASE WHEN p.MEASURE = 'FCE_SUM'      THEN p.MEASURE_VALUE_NUM ELSE 0 END) AS Total_FCEs,
    SUM(CASE WHEN p.MEASURE = 'FCE_BED_DAYS' THEN p.MEASURE_VALUE_NUM ELSE 0 END) AS Total_Bed_Days,

    -- Day cases
    ROUND(SUM(CASE WHEN p.MEASURE = 'FCE_DAY' THEN p.MEASURE_VALUE_NUM ELSE 0 END) * 100.0 /
          NULLIF(SUM(CASE WHEN p.MEASURE = 'FCE_SUM' THEN p.MEASURE_VALUE_NUM ELSE 0 END), 0), 1)
        AS Day_Case_Rate_Pct,

    -- Emergency pressure
    SUM(CASE WHEN p.MEASURE = 'FAE_EMERGENCY_SUM' THEN p.MEASURE_VALUE_NUM ELSE 0 END) AS Emergency_FAEs,
    ROUND(SUM(CASE WHEN p.MEASURE = 'FAE_EMERGENCY_SUM' THEN p.MEASURE_VALUE_NUM ELSE 0 END) * 100.0 /
          NULLIF(SUM(CASE WHEN p.MEASURE = 'FAE_SUM' THEN p.MEASURE_VALUE_NUM ELSE 0 END), 0), 1)
        AS Emergency_Rate_Pct,

    -- Waits
    ROUND(MAX(CASE WHEN p.MEASURE = 'ELECDUR_CALC_Mean' THEN p.MEASURE_VALUE_NUM END), 1) AS Mean_Wait_Days,
    MAX(CASE WHEN p.MEASURE = 'ELECDUR_CALC_Median'     THEN p.MEASURE_VALUE_NUM END)     AS Median_Wait_Days,

    -- Long waits
    SUM(CASE WHEN p.MEASURE = 'MONTHS18_ABOVE_Sum' THEN p.MEASURE_VALUE_NUM ELSE 0 END) AS Waited_18m_Plus,
    SUM(CASE WHEN p.MEASURE IN ('MONTHS6_9_Sum','MONTHS9_12_Sum',
                                'MONTHS12_18_Sum','MONTHS18_ABOVE_Sum')
             THEN p.MEASURE_VALUE_NUM ELSE 0 END) AS Long_Waits_6m_Plus,

    -- Share of England's 18m+ waits (denominator read from the England row)
    ROUND(SUM(CASE WHEN p.MEASURE = 'MONTHS18_ABOVE_Sum' THEN p.MEASURE_VALUE_NUM ELSE 0 END)
          * 100.0 / MAX(e.Eng_18m), 1) AS Pct_Of_England_18m_Waits,

    -- Wait rank: 1 = shortest mean wait
    RANK() OVER (
        ORDER BY MAX(CASE WHEN p.MEASURE = 'ELECDUR_CALC_Mean' THEN p.MEASURE_VALUE_NUM END) ASC
    ) AS Wait_Rank_Shortest_1

FROM HES.vw_Planning p
CROSS JOIN England e
WHERE p.IS_REGION = 1
  AND p.REPORTING_PERIOD = 2425
GROUP BY p.ORG_DESCRIPTION, p.ORG_CODE
ORDER BY Waited_18m_Plus DESC;
-- Top three by 18m+ waits: South West 31,415 · Midlands 9,160 · North West 8,370
```

---

## 8 — 18m+ Waits by Region

```sql
/* ============================================================================
   BLOCK 8 — 18 MONTH+ WAITS BY REGION
   ============================================================================
   Purpose  : Compares each region's share of England's 18m+ waits with its
              share of activity.

   Insight  : South West had 31,415 of England's 72,587 admissions after an
              18m+ wait (43.3%), with only 10.6% of FCEs. Its share of long
              waits is 4.09 times its share of activity.

   Power BI measures : Waited 18 Months Plus, Share of England 18m+ Waits
   ============================================================================ */

WITH England AS (
    SELECT
        SUM(CASE WHEN MEASURE = 'FCE_SUM'            THEN MEASURE_VALUE_NUM ELSE 0 END) AS Eng_FCEs,
        SUM(CASE WHEN MEASURE = 'MONTHS18_ABOVE_Sum' THEN MEASURE_VALUE_NUM ELSE 0 END) AS Eng_18m
    FROM HES.vw_Planning
    WHERE IS_ENGLAND = 1 AND REPORTING_PERIOD = 2425
),
Regions AS (
    SELECT
        ORG_DESCRIPTION                                                            AS Region,
        SUM(CASE WHEN MEASURE = 'FCE_SUM'            THEN MEASURE_VALUE_NUM ELSE 0 END) AS FCEs,
        SUM(CASE WHEN MEASURE = 'MONTHS18_ABOVE_Sum' THEN MEASURE_VALUE_NUM ELSE 0 END) AS W18,
        SUM(CASE WHEN MEASURE = 'MONTHS12_18_Sum'    THEN MEASURE_VALUE_NUM ELSE 0 END) AS W12_18
    FROM HES.vw_Planning
    WHERE IS_REGION = 1 AND REPORTING_PERIOD = 2425
    GROUP BY ORG_DESCRIPTION
)
SELECT
    r.Region,
    r.FCEs                                               AS Total_FCEs,
    ROUND(r.FCEs * 100.0 / e.Eng_FCEs, 1)                AS Pct_England_FCEs,
    r.W18                                                AS Waited_18m_Plus,
    r.W12_18                                             AS Waited_12_to_18m,
    r.W18 + r.W12_18                                     AS Waited_12m_Plus,
    ROUND(r.W18 * 100.0 / e.Eng_18m, 1)                  AS Pct_England_18m_Waits,

    -- Above 1 = the region has a bigger share of 18m+ waits than of activity
    ROUND((r.W18 * 1.0 / e.Eng_18m) / NULLIF(r.FCEs * 1.0 / e.Eng_FCEs, 0), 2)
                                                         AS Long_Wait_Concentration_Ratio
FROM Regions r
CROSS JOIN England e
ORDER BY r.W18 DESC;
-- South West: 43.3% of 18m+ waits, 10.6% of FCEs, ratio 4.09
```

---

## 9 — 18m+ What-if Scenario

```sql
/* ============================================================================
   BLOCK 9 — 18 MONTH+ WHAT-IF SCENARIO
   ============================================================================
   Purpose  : The SQL version of the model's What-if slider: how many 18m+
              waits there would be by region if they were cut by 0% to 50%.

   Caveat   : Illustrative only. HES counts completed waits (patients who
              were admitted), not the people still waiting, so this is not a
              forecast of the waiting list or a clearance date. For the live
              waiting list, use the RTT waiting times statistics.

   Power BI measures : Scenario Reduction %, Waited 18 Months Plus (Scenario)
   ============================================================================ */

WITH Regions AS (
    SELECT
        ORG_DESCRIPTION AS Region,
        SUM(CASE WHEN MEASURE = 'MONTHS18_ABOVE_Sum' THEN MEASURE_VALUE_NUM ELSE 0 END) AS W18
    FROM HES.vw_Planning
    WHERE IS_REGION = 1 AND REPORTING_PERIOD = 2425
    GROUP BY ORG_DESCRIPTION
),
Scenarios AS (
    SELECT Reduction_Pct
    FROM (VALUES (0), (10), (20), (30), (40), (50)) AS s(Reduction_Pct)
)
SELECT
    r.Region,
    s.Reduction_Pct,
    r.W18                                                AS Waited_18m_Plus,
    ROUND(r.W18 * (1 - s.Reduction_Pct / 100.0), 0)      AS Waited_18m_Plus_Scenario,
    ROUND(r.W18 * s.Reduction_Pct / 100.0, 0)            AS Fewer_18m_Waits
FROM Regions r
CROSS JOIN Scenarios s
ORDER BY r.W18 DESC, s.Reduction_Pct;
-- South West at a 20% reduction: 31,415 -> 25,132 (6,283 fewer)
```

---

## 10 — IMD Deprivation Gradient

```sql
/* ============================================================================
   BLOCK 10 — IMD DEPRIVATION GRADIENT, ALL 10 DECILES
   ============================================================================
   Purpose  : FCEs, emergency admissions and bed days for each IMD decile,
              most deprived first.

   Insight  : The emergency rate falls at every step, from 42.0% in the most
              deprived decile to 32.6% in the least deprived. FCEs fall at
              almost every step, from 2.46M to 1.92M; the one exception is
              'Less deprived 40-50%' (2.21M), slightly above 'More deprived
              40-50%' (2.20M). These are crude counts, not age-standardised.

   Power BI measures : IMD FCEs, IMD FAEs, IMD Emergency Admissions,
                       IMD Bed Days, IMD Emergency Rate %
   NHS framework     : Core20PLUS5 — https://www.england.nhs.uk/about/equality/equality-hub/national-healthcare-inequalities-improvement-programme/core20plus5/
   ============================================================================ */

SELECT
    Code                                                             AS IMD_Decile,
    IMD_SORT_ORDER,                      -- 1 = most deprived, 10 = least deprived

    SUM(CASE WHEN Measure = 'FCE_SUM'           THEN Measure_Value_Num ELSE 0 END) AS Total_FCEs,
    SUM(CASE WHEN Measure = 'FAE_SUM'           THEN Measure_Value_Num ELSE 0 END) AS Total_FAEs,
    SUM(CASE WHEN Measure = 'FAE_EMERGENCY_Sum' THEN Measure_Value_Num ELSE 0 END) AS Emergency_FAEs,
    SUM(CASE WHEN Measure = 'FCE_BED_DAYS'      THEN Measure_Value_Num ELSE 0 END) AS Total_Bed_Days,

    -- Emergency rate = emergency FAEs / all FAEs (same as the model)
    ROUND(
        SUM(CASE WHEN Measure = 'FAE_EMERGENCY_Sum' THEN Measure_Value_Num ELSE 0 END) * 100.0 /
        NULLIF(SUM(CASE WHEN Measure = 'FAE_SUM' THEN Measure_Value_Num ELSE 0 END), 0),
    1) AS Emergency_Rate_Pct,            -- most deprived 42.0, least deprived 32.6

    ROUND(
        SUM(CASE WHEN Measure = 'FCE_BED_DAYS' THEN Measure_Value_Num ELSE 0 END) /
        NULLIF(SUM(CASE WHEN Measure = 'FCE_SUM' THEN Measure_Value_Num ELSE 0 END), 0),
    2) AS Bed_Days_per_FCE,              -- most deprived 2.24, least deprived 1.86

    ROUND(
        SUM(CASE WHEN Measure = 'FCE_SUM' THEN Measure_Value_Num ELSE 0 END) * 100.0 /
        SUM(SUM(CASE WHEN Measure = 'FCE_SUM' THEN Measure_Value_Num ELSE 0 END)) OVER (),
    1) AS Pct_Of_All_IMD_FCEs

FROM HES.vw_Other
WHERE Category = 'IMD_Decile'
  AND IMD_SORT_ORDER < 99
GROUP BY Code, IMD_SORT_ORDER
ORDER BY IMD_SORT_ORDER ASC;
```

---

## 11 — Deprivation Inequality Gap

```sql
/* ============================================================================
   BLOCK 11 — DEPRIVATION INEQUALITY GAP
   ============================================================================
   Purpose  : Absolute and relative gaps between the most and least deprived
              deciles.

   Insight  : The most deprived decile had 1.60 times as many emergency
              admissions as the least deprived (832,523 vs 521,340), and
              1,921,388 more bed days (+53.7%). Deciles have roughly equal
              populations, so crude counts give a fair first comparison, but
              they are not age-standardised.

   Power BI measures : Most Deprived FCEs, Least Deprived FCEs,
                       Deprivation FCE Uplift %, Deprivation Emergency Gap,
                       Deprivation Emergency Ratio, Deprivation Bed Day Uplift %
   ============================================================================ */

WITH DeprivationPoles AS (
    SELECT
        SUM(CASE WHEN Code = 'Most deprived 10%'  AND Measure = 'FCE_SUM'           THEN Measure_Value_Num ELSE 0 END) AS Most_Dep_FCEs,
        SUM(CASE WHEN Code = 'Most deprived 10%'  AND Measure = 'FAE_SUM'           THEN Measure_Value_Num ELSE 0 END) AS Most_Dep_FAEs,
        SUM(CASE WHEN Code = 'Most deprived 10%'  AND Measure = 'FAE_EMERGENCY_Sum' THEN Measure_Value_Num ELSE 0 END) AS Most_Dep_Emergency,
        SUM(CASE WHEN Code = 'Most deprived 10%'  AND Measure = 'FCE_BED_DAYS'      THEN Measure_Value_Num ELSE 0 END) AS Most_Dep_BedDays,
        SUM(CASE WHEN Code = 'Least deprived 10%' AND Measure = 'FCE_SUM'           THEN Measure_Value_Num ELSE 0 END) AS Least_Dep_FCEs,
        SUM(CASE WHEN Code = 'Least deprived 10%' AND Measure = 'FAE_SUM'           THEN Measure_Value_Num ELSE 0 END) AS Least_Dep_FAEs,
        SUM(CASE WHEN Code = 'Least deprived 10%' AND Measure = 'FAE_EMERGENCY_Sum' THEN Measure_Value_Num ELSE 0 END) AS Least_Dep_Emergency,
        SUM(CASE WHEN Code = 'Least deprived 10%' AND Measure = 'FCE_BED_DAYS'      THEN Measure_Value_Num ELSE 0 END) AS Least_Dep_BedDays
    FROM HES.vw_Other
    WHERE Category = 'IMD_Decile'
)
SELECT
    Most_Dep_FCEs,                                                   -- 2,457,589
    Least_Dep_FCEs,                                                  -- 1,922,609
    Most_Dep_FCEs - Least_Dep_FCEs                                   AS FCE_Gap,              -- 534,980
    ROUND((Most_Dep_FCEs - Least_Dep_FCEs) * 100.0 /
          NULLIF(Least_Dep_FCEs, 0), 1)                              AS FCE_Uplift_Pct,       -- 27.8

    Most_Dep_Emergency,                                              -- 832,523
    Least_Dep_Emergency,                                             -- 521,340
    Most_Dep_Emergency - Least_Dep_Emergency                         AS Emergency_Gap,        -- 311,183
    ROUND(Most_Dep_Emergency * 1.0 / NULLIF(Least_Dep_Emergency, 0), 2)
                                                                     AS Deprivation_Emergency_Ratio, -- 1.60

    ROUND(Most_Dep_Emergency  * 100.0 / NULLIF(Most_Dep_FAEs, 0), 1)  AS Most_Dep_Emergency_Rate_Pct,  -- 42.0
    ROUND(Least_Dep_Emergency * 100.0 / NULLIF(Least_Dep_FAEs, 0), 1) AS Least_Dep_Emergency_Rate_Pct, -- 32.6

    Most_Dep_BedDays - Least_Dep_BedDays                             AS Bed_Day_Gap,          -- 1,921,388
    ROUND((Most_Dep_BedDays - Least_Dep_BedDays) * 100.0 /
          NULLIF(Least_Dep_BedDays, 0), 1)                           AS Bed_Day_Uplift_Pct    -- 53.7

FROM DeprivationPoles;
```

---

## 12 — Ethnicity Breakdown

```sql
/* ============================================================================
   BLOCK 12 — ETHNICITY FCEs AND EMERGENCY RATE BY BROAD GROUP
   ============================================================================
   Purpose  : Admission patterns across broad ethnic groups, using
              ETHNIC_GROUP_BROAD from the staging view.

   Insight  : Ethnicity is not stated or not known for 13.0% of FCEs. Those
              records may not be spread evenly across groups, so caveat any
              comparison between groups. Rates are crude, not
              age-standardised, and HES gives no population denominators.

   Power BI measures : Ethnicity FCEs (National), Ethnicity Share of FCEs %
   ============================================================================ */

SELECT
    ETHNIC_GROUP_BROAD                                               AS Ethnic_Group,
    IS_ETHNIC_MINORITY,

    SUM(CASE WHEN Measure = 'FCE_SUM'           THEN Measure_Value_Num ELSE 0 END) AS Total_FCEs,
    SUM(CASE WHEN Measure = 'FAE_SUM'           THEN Measure_Value_Num ELSE 0 END) AS Total_FAEs,
    SUM(CASE WHEN Measure = 'FAE_EMERGENCY_Sum' THEN Measure_Value_Num ELSE 0 END) AS Emergency_FAEs,
    SUM(CASE WHEN Measure = 'FCE_BED_DAYS'      THEN Measure_Value_Num ELSE 0 END) AS Total_Bed_Days,

    ROUND(
        SUM(CASE WHEN Measure = 'FAE_EMERGENCY_Sum' THEN Measure_Value_Num ELSE 0 END) * 100.0 /
        NULLIF(SUM(CASE WHEN Measure = 'FAE_SUM' THEN Measure_Value_Num ELSE 0 END), 0),
    1) AS Emergency_Rate_Pct,

    ROUND(
        SUM(CASE WHEN Measure = 'FCE_SUM' THEN Measure_Value_Num ELSE 0 END) * 100.0 /
        SUM(SUM(CASE WHEN Measure = 'FCE_SUM' THEN Measure_Value_Num ELSE 0 END)) OVER (),
    1) AS Pct_Of_All_FCEs,

    CASE WHEN ETHNIC_GROUP_BROAD = 'Unknown' THEN 'DATA QUALITY RISK' ELSE 'OK' END
        AS Data_Quality_Flag

FROM HES.vw_Other
WHERE Category = 'ETHNICITY'
GROUP BY ETHNIC_GROUP_BROAD, IS_ETHNIC_MINORITY
ORDER BY Total_FCEs DESC;
-- White 72.8% of FCEs · Unknown 13.0% · Asian 6.9% · Black 3.3%
```

---

## 13 — Ethnicity Data Quality

```sql
/* ============================================================================
   BLOCK 13 — ETHNICITY NOT STATED RATE (data quality KPI)
   ============================================================================
   Purpose  : Share of FCEs with ethnicity 'Not stated' or 'Not known'.

   Insight  : 13.0% (2,929,044 FCEs: 1,973,824 not stated and 955,220 not
              known). That limits equity analysis such as Core20PLUS5, which
              depends on knowing patients' ethnicity.

   RAG bands: The thresholds below (5%, 10%, 15%) are illustrative local
              thresholds, not national standards. Set them to your own data
              quality policy.

   Power BI measure : Ethnicity Not Stated Rate %
   ============================================================================ */

WITH EthnicityBase AS (
    SELECT
        Code,
        SUM(CASE WHEN Measure = 'FCE_SUM' THEN Measure_Value_Num ELSE 0 END) AS FCEs
    FROM HES.vw_Other
    WHERE Category = 'ETHNICITY'
    GROUP BY Code
),
EthnicityTotals AS (
    SELECT
        SUM(FCEs)                                                     AS Total_FCEs,
        SUM(CASE WHEN Code IN ('Not stated','Not known') THEN FCEs ELSE 0 END) AS Missing_FCEs,
        SUM(CASE WHEN Code = 'Not stated' THEN FCEs ELSE 0 END)      AS Not_Stated,
        SUM(CASE WHEN Code = 'Not known'  THEN FCEs ELSE 0 END)      AS Not_Known
    FROM EthnicityBase
)
SELECT
    Total_FCEs,                                                      -- 22,555,615
    Missing_FCEs,                                                    -- 2,929,044
    Not_Stated,                                                      -- 1,973,824
    Not_Known,                                                       -- 955,220
    Total_FCEs - Missing_FCEs                                        AS Known_Ethnicity_FCEs,

    ROUND(Missing_FCEs * 100.0 / NULLIF(Total_FCEs, 0), 1)          AS Ethnicity_Not_Stated_Rate_Pct, -- 13.0

    CASE
        WHEN Missing_FCEs * 100.0 / NULLIF(Total_FCEs, 0) > 15 THEN 'RED: above 15%'
        WHEN Missing_FCEs * 100.0 / NULLIF(Total_FCEs, 0) > 10 THEN 'AMBER: 10% to 15%'
        WHEN Missing_FCEs * 100.0 / NULLIF(Total_FCEs, 0) > 5  THEN 'YELLOW: 5% to 10%'
        ELSE 'GREEN: 5% or less'
    END AS Data_Quality_RAG              -- AMBER

FROM EthnicityTotals;
```

---

## 14 — Age Band Distribution

```sql
/* ============================================================================
   BLOCK 14 — AGE BAND FCE DISTRIBUTION
   ============================================================================
   Purpose  : FCEs by age band for England, with share and cumulative share.

   Insight  : 75–79 is the largest single age band (2,276,417 FCEs). Patients
              aged 75+ account for 27.5% of all FCEs. The bands sum to
              22,267,153, which is 288,462 less than total FCEs because age is
              not recorded for some episodes; percentages here use the sum of
              the bands.

   Power BI measures : FCEs by Age Band, FCEs Aged 75 Plus, FCEs Under 16,
                       FCEs Aged 16 to 64
   ============================================================================ */

WITH AgeBands AS (
    SELECT
        MEASURE,
        MEASURE_VALUE_NUM AS FCEs,
        CASE MEASURE
            WHEN 'Age_0_Sum'       THEN 1  WHEN 'Age_1_4_Sum'     THEN 2
            WHEN 'Age_5_9_Sum'     THEN 3  WHEN 'Age_10_14_Sum'   THEN 4
            WHEN 'Age_15_Sum'      THEN 5  WHEN 'Age_16_Sum'      THEN 6
            WHEN 'Age_17_Sum'      THEN 7  WHEN 'Age_18_Sum'      THEN 8
            WHEN 'Age_19_Sum'      THEN 9  WHEN 'Age_20_24_Sum'   THEN 10
            WHEN 'Age_25_29_Sum'   THEN 11 WHEN 'Age_30_34_Sum'   THEN 12
            WHEN 'Age_35_39_Sum'   THEN 13 WHEN 'Age_40_44_Sum'   THEN 14
            WHEN 'Age_45_49_Sum'   THEN 15 WHEN 'Age_50_54_Sum'   THEN 16
            WHEN 'Age_55_59_Sum'   THEN 17 WHEN 'Age_60_64_Sum'   THEN 18
            WHEN 'Age_65_69_Sum'   THEN 19 WHEN 'Age_70_74_Sum'   THEN 20
            WHEN 'Age_75_79_Sum'   THEN 21 WHEN 'Age_80_84_Sum'   THEN 22
            WHEN 'Age_85_89_Sum'   THEN 23 WHEN 'Age_90_Over_Sum' THEN 24
        END AS Sort_Order
    FROM HES.vw_Planning
    WHERE IS_ENGLAND = 1
      AND MEASURE_TYPE = 'FCE patient age'
      AND MEASURE_VALUE_NUM IS NOT NULL
      AND REPORTING_PERIOD = 2425
)
SELECT
    MEASURE                                                          AS Age_Band_Code,
    CASE MEASURE
        WHEN 'Age_0_Sum'       THEN 'Under 1'
        WHEN 'Age_1_4_Sum'     THEN '1-4'
        WHEN 'Age_5_9_Sum'     THEN '5-9'
        WHEN 'Age_10_14_Sum'   THEN '10-14'
        WHEN 'Age_15_Sum'      THEN '15'
        WHEN 'Age_16_Sum'      THEN '16'
        WHEN 'Age_17_Sum'      THEN '17'
        WHEN 'Age_18_Sum'      THEN '18'
        WHEN 'Age_19_Sum'      THEN '19'
        WHEN 'Age_20_24_Sum'   THEN '20-24'
        WHEN 'Age_25_29_Sum'   THEN '25-29'
        WHEN 'Age_30_34_Sum'   THEN '30-34'
        WHEN 'Age_35_39_Sum'   THEN '35-39'
        WHEN 'Age_40_44_Sum'   THEN '40-44'
        WHEN 'Age_45_49_Sum'   THEN '45-49'
        WHEN 'Age_50_54_Sum'   THEN '50-54'
        WHEN 'Age_55_59_Sum'   THEN '55-59'
        WHEN 'Age_60_64_Sum'   THEN '60-64'
        WHEN 'Age_65_69_Sum'   THEN '65-69'
        WHEN 'Age_70_74_Sum'   THEN '70-74'
        WHEN 'Age_75_79_Sum'   THEN '75-79'
        WHEN 'Age_80_84_Sum'   THEN '80-84'
        WHEN 'Age_85_89_Sum'   THEN '85-89'
        WHEN 'Age_90_Over_Sum' THEN '90+'
        ELSE MEASURE
    END                                                              AS Age_Band,
    FCEs,
    ROUND(FCEs * 100.0 / SUM(FCEs) OVER (), 1)                       AS Pct_Of_Banded_FCEs,
    ROUND(SUM(FCEs) OVER (ORDER BY Sort_Order ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
          * 100.0 / SUM(FCEs) OVER (), 1)                            AS Cumulative_Pct,
    RANK() OVER (ORDER BY FCEs DESC)                                 AS Volume_Rank,
    CASE
        WHEN Sort_Order <= 5  THEN 'Under 16'
        WHEN Sort_Order <= 18 THEN '16-64'
        WHEN Sort_Order <= 20 THEN '65-74'
        ELSE '75+'
    END                                                              AS Life_Stage
FROM AgeBands
ORDER BY Sort_Order;
-- Volume_Rank 1 = 75-79 (2,276,417)
```

---

## 15 — Gender Analysis

```sql
/* ============================================================================
   BLOCK 15 — GENDER ANALYSIS
   ============================================================================
   Purpose  : Male and female FCE volumes, with maternity admissions for
              context.

   Insight  : 12.28M female vs 10.13M male FCEs (54.8% female among FCEs with
              a known gender; 21.3% more female than male FCEs). Maternity
              (ICD-10 chapter O00-O99) accounts for 1.32M admissions, about
              61% of the 2.16M difference in size. The planning file has no
              gender-by-age split, so it cannot show where the rest of the
              difference comes from.

   Power BI measures : Male FCEs, Female FCEs, Gender Unknown FCEs,
                       Female % of FCEs
   ============================================================================ */

SELECT
    SUM(CASE WHEN MEASURE = 'FCE_MALE_SUM'           THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Male_FCEs,                    -- 10,125,067

    SUM(CASE WHEN MEASURE = 'FCE_FEMALE_SUM'         THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Female_FCEs,                  -- 12,282,856

    SUM(CASE WHEN MEASURE = 'FCE_UNKNOWN_GENDER_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Unknown_Gender_FCEs,          -- 147,692 (0.7% of FCEs)

    ROUND(
        SUM(CASE WHEN MEASURE = 'FCE_FEMALE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END) * 100.0 /
        NULLIF(
            SUM(CASE WHEN MEASURE = 'FCE_MALE_SUM'   THEN MEASURE_VALUE_NUM ELSE 0 END) +
            SUM(CASE WHEN MEASURE = 'FCE_FEMALE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END),
        0), 1) AS Female_Pct_Of_Known,   -- 54.8

    SUM(CASE WHEN MEASURE = 'FCE_FEMALE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END) -
    SUM(CASE WHEN MEASURE = 'FCE_MALE_SUM'   THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Female_Minus_Male_FCEs,       -- 2,157,789

    ROUND((
        SUM(CASE WHEN MEASURE = 'FCE_FEMALE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END) -
        SUM(CASE WHEN MEASURE = 'FCE_MALE_SUM'   THEN MEASURE_VALUE_NUM ELSE 0 END)
    ) * 100.0 /
    NULLIF(SUM(CASE WHEN MEASURE = 'FCE_MALE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    1) AS Female_Pct_Above_Male,         -- 21.3

    -- Maternity: FAEs with a primary diagnosis in ICD-10 chapter O00-O99
    SUM(CASE WHEN MEASURE = 'O00_O99' THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Maternity_FAEs                -- 1,317,464

FROM HES.vw_Planning
WHERE IS_ENGLAND = 1
  AND REPORTING_PERIOD = 2425;
```

---

## 16 — ICD-10 Diagnosis Chapter Ranking

```sql
/* ============================================================================
   BLOCK 16 — ICD-10 DIAGNOSIS CHAPTER RANKING
   ============================================================================
   Purpose  : Ranks the 21 published ICD-10 chapter groups by FAE volume
              (primary diagnosis). The chapters sum exactly to total FAEs.

   Insight  : Neoplasms (C00-D48, 2.52M) and digestive (K00-K93, 2.51M) are
              the two largest chapters: 27.2% of all 18.47M admissions
              together. Neoplasms alone is larger than respiratory and
              circulatory combined (2.12M). Mental and behavioural disorders
              (F00-F99) are 0.7%; see Block 26 for why.

   Power BI measures : Admissions by Diagnosis Chapter,
                       Mental Health Admissions (F00-F99)
   ============================================================================ */

SELECT
    MEASURE                                                          AS ICD10_Chapter_Code,

    CASE MEASURE
        WHEN 'A00_B99' THEN 'Certain infectious and parasitic diseases'
        WHEN 'C00_D48' THEN 'Neoplasms'
        WHEN 'D50_D89' THEN 'Diseases of the blood and immune mechanism'
        WHEN 'E00_E90' THEN 'Endocrine, nutritional and metabolic diseases'
        WHEN 'F00_F99' THEN 'Mental and behavioural disorders'
        WHEN 'G00_G99' THEN 'Diseases of the nervous system'
        WHEN 'H00_H59' THEN 'Diseases of the eye and adnexa'
        WHEN 'H60_H95' THEN 'Diseases of the ear and mastoid process'
        WHEN 'I00_I99' THEN 'Diseases of the circulatory system'
        WHEN 'J00_J99' THEN 'Diseases of the respiratory system'
        WHEN 'K00_K93' THEN 'Diseases of the digestive system'
        WHEN 'L00_L99' THEN 'Diseases of the skin and subcutaneous tissue'
        WHEN 'M00_M99' THEN 'Diseases of the musculoskeletal system'
        WHEN 'N00_N99' THEN 'Diseases of the genitourinary system'
        WHEN 'O00_O99' THEN 'Pregnancy, childbirth and the puerperium'
        WHEN 'P00_P96' THEN 'Certain conditions originating in the perinatal period'
        WHEN 'Q00_Q99' THEN 'Congenital malformations'
        WHEN 'R00_R99' THEN 'Symptoms, signs and abnormal findings'
        WHEN 'S00_T98' THEN 'Injury, poisoning and other external causes'
        WHEN 'U00_U89' THEN 'Codes for special purposes (includes COVID-19)'
        WHEN 'Z00_Z99' THEN 'Factors influencing health status'
        ELSE MEASURE
    END                                                              AS Chapter_Name,

    MEASURE_VALUE_NUM                                                AS FAEs,
    ROUND(MEASURE_VALUE_NUM * 100.0 / SUM(MEASURE_VALUE_NUM) OVER (), 1) AS Pct_Of_Total_FAEs,
    RANK() OVER (ORDER BY MEASURE_VALUE_NUM DESC)                    AS Volume_Rank

FROM HES.vw_Planning
WHERE IS_ENGLAND = 1
  AND MEASURE_TYPE = 'FAE primary diagnosis chapter'
  AND MEASURE_VALUE_NUM IS NOT NULL
  AND REPORTING_PERIOD = 2425
ORDER BY FAEs DESC;
-- 1 Neoplasms 2,517,314 (13.6%) · 2 Digestive 2,513,714 (13.6%) · 3 Symptoms and signs 2,086,280 (11.3%)
```

---

## 17 — No Procedure FCEs

```sql
/* ============================================================================
   BLOCK 17 — FCEs WITH NO PROCEDURE
   ============================================================================
   Purpose  : Size of the activity with no OPCS-4 procedure recorded, mostly
              medical admissions.

   Insight  : 9,017,535 FCEs (40.0%) have no procedure. Procedure-based
              efficiency work (theatres, day surgery) does not reach this
              activity. This file has no length of stay for no-procedure FCEs,
              so it cannot show how much of the mean to median gap in length
              of stay (4.69 vs 1 day) they cause.

   Power BI measures : No Procedure FCEs, No Procedure % of FCEs
   ============================================================================ */

SELECT
    SUM(CASE WHEN MEASURE = 'No_Procedure_Sum' THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS No_Procedure_FCEs,            -- 9,017,535

    SUM(CASE WHEN MEASURE = 'FCE_SUM'          THEN MEASURE_VALUE_NUM ELSE 0 END) -
    SUM(CASE WHEN MEASURE = 'No_Procedure_Sum' THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS With_Procedure_FCEs,          -- 13,538,080

    ROUND(
        SUM(CASE WHEN MEASURE = 'No_Procedure_Sum' THEN MEASURE_VALUE_NUM ELSE 0 END) * 100.0 /
        NULLIF(SUM(CASE WHEN MEASURE = 'FCE_SUM'   THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    1) AS No_Procedure_Rate_Pct,         -- 40.0

    SUM(CASE WHEN MEASURE = 'FCE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Total_FCEs                    -- 22,555,615

FROM HES.vw_Planning
WHERE IS_ENGLAND = 1
  AND REPORTING_PERIOD = 2425;
```

---

## 18 — Top OPCS-4 Procedures

```sql
/* ============================================================================
   BLOCK 18 — TOP 20 OPCS-4 PROCEDURES BY FCE VOLUME
   ============================================================================
   Purpose  : The highest-volume 4-character procedures in England, with
              emergency share and day case rate.

   Note     : FCEs are counted by main procedure. Code '-' (no procedure) and
              '&' (invalid or unknown code) are excluded. The emergency column
              counts FAEs, so it is divided by FAEs, not FCEs.

   Power BI measures : Procedure FCEs (National),
                       Day Case Rate % by Procedure (National)
   ============================================================================ */

SELECT TOP 20
    p.Code                                                           AS OPCS4_Code,
    LEFT(p.Code, 1)                                                  AS Chapter_Letter,

    SUM(CASE WHEN p.Measure = 'FCE_Sum'           THEN p.Measure_Value_Num ELSE 0 END) AS Total_FCEs,
    SUM(CASE WHEN p.Measure = 'FAE_Sum'           THEN p.Measure_Value_Num ELSE 0 END) AS Total_FAEs,
    SUM(CASE WHEN p.Measure = 'FAE_EMERGENCY_Sum' THEN p.Measure_Value_Num ELSE 0 END) AS Emergency_FAEs,

    ROUND(
        SUM(CASE WHEN p.Measure = 'FAE_EMERGENCY_Sum' THEN p.Measure_Value_Num ELSE 0 END) * 100.0 /
        NULLIF(SUM(CASE WHEN p.Measure = 'FAE_Sum'    THEN p.Measure_Value_Num ELSE 0 END), 0),
    1) AS Emergency_Rate_Pct,

    ROUND(
        SUM(CASE WHEN p.Measure = 'FCE_DAY_CASES_Sum' THEN p.Measure_Value_Num ELSE 0 END) * 100.0 /
        NULLIF(SUM(CASE WHEN p.Measure = 'FCE_Sum'    THEN p.Measure_Value_Num ELSE 0 END), 0),
    1) AS Day_Case_Rate_Pct

FROM HES.vw_Procedures p
WHERE p.Category = 'OPERTN_4_01'
  AND p.Code NOT IN ('-', '&')
GROUP BY p.Code
ORDER BY Total_FCEs DESC;
-- Top 3: X29.2 (759,417) · C75.1 (674,142) · U21.2 (556,036)
```

---

## 19 — Procedure Chapter Summary

```sql
/* ============================================================================
   BLOCK 19 — PROCEDURE CHAPTER SUMMARY (OPCS-4 chapters A to Z)
   ============================================================================
   Purpose  : Rolls 3-character procedures up to OPCS-4 chapters.

   Insight  : Chapter X (miscellaneous operations, which includes
              chemotherapy and drug delivery) is the largest at 2.75M FCEs,
              then U (diagnostic imaging, testing and rehabilitation, 2.02M)
              and H (lower digestive tract, 1.21M). Chapter C (eye, 1.02M) has
              the highest day case rate of the large surgical chapters.

   Power BI measure : FCEs by Procedure Group
   ============================================================================ */

SELECT
    LEFT(Code, 1)                                                    AS OPCS_Chapter,
    CASE LEFT(Code, 1)
        WHEN 'A' THEN 'Nervous system'
        WHEN 'B' THEN 'Endocrine system and breast'
        WHEN 'C' THEN 'Eye'
        WHEN 'D' THEN 'Ear'
        WHEN 'E' THEN 'Respiratory tract'
        WHEN 'F' THEN 'Mouth'
        WHEN 'G' THEN 'Upper digestive tract'
        WHEN 'H' THEN 'Lower digestive tract'
        WHEN 'J' THEN 'Other abdominal organs, principally digestive'
        WHEN 'K' THEN 'Heart'
        WHEN 'L' THEN 'Arteries and veins'
        WHEN 'M' THEN 'Urinary'
        WHEN 'N' THEN 'Male genital organs'
        WHEN 'P' THEN 'Lower female genital tract'
        WHEN 'Q' THEN 'Upper female genital tract'
        WHEN 'R' THEN 'Female genital tract (pregnancy and childbirth)'
        WHEN 'S' THEN 'Skin'
        WHEN 'T' THEN 'Soft tissue'
        WHEN 'U' THEN 'Diagnostic imaging, testing and rehabilitation'
        WHEN 'V' THEN 'Bones and joints of skull and spine'
        WHEN 'W' THEN 'Other bones and joints'
        WHEN 'X' THEN 'Miscellaneous operations'
        WHEN 'Y' THEN 'Subsidiary: methods of operation'
        WHEN 'Z' THEN 'Subsidiary: sites of operation'
        ELSE 'Other'                      -- chapter O (36,630 FCEs) is not in this lookup
    END                                                              AS Chapter_Name,

    SUM(CASE WHEN Measure = 'FCE_Sum'           THEN Measure_Value_Num ELSE 0 END) AS Total_FCEs,
    SUM(CASE WHEN Measure = 'FAE_EMERGENCY_Sum' THEN Measure_Value_Num ELSE 0 END) AS Emergency_FAEs,
    SUM(CASE WHEN Measure = 'FCE_DAY_CASES_Sum' THEN Measure_Value_Num ELSE 0 END) AS Day_Case_FCEs,

    ROUND(
        SUM(CASE WHEN Measure = 'FCE_DAY_CASES_Sum' THEN Measure_Value_Num ELSE 0 END) * 100.0 /
        NULLIF(SUM(CASE WHEN Measure = 'FCE_Sum' THEN Measure_Value_Num ELSE 0 END), 0),
    1) AS Day_Case_Rate_Pct

FROM HES.vw_Procedures
WHERE Category = 'OPERTN_3_01'
  AND Code NOT IN ('-', '&')              -- no procedure / unknown code
GROUP BY LEFT(Code, 1)
ORDER BY Total_FCEs DESC;
```

---

## 20 — Specialty Demand Analysis

```sql
/* ============================================================================
   BLOCK 20 — SPECIALTY DEMAND ANALYSIS (MAIN SPECIALTY)
   ============================================================================
   Purpose  : Ranks main specialties by FCEs, with emergency rate, bed days
              per FCE and mean elective wait.

   Insight  : General internal medicine (300) has 3.27M FCEs, 1.73M emergency
              admissions (26% of all emergency FAEs) and 8.64M bed days.
              Geriatric medicine (430) averages 5.9 bed days per FCE, more
              than twice general medicine's 2.6.

   Note     : Code '&' (not known) is excluded; TRY_CAST guards the numeric
              grouping. Names follow the NHS Data Dictionary MAIN SPECIALTY
              CODE list (data/reference/main_specialty.csv has all codes).

   Power BI measures : Specialty FCEs (National),
                       Specialty Emergency Rate % (National),
                       Specialty Mean Length of Stay (National)
   ============================================================================ */

SELECT
    o.Code                                                           AS Specialty_Code,

    CASE o.Code
        WHEN '100' THEN 'General Surgery'
        WHEN '101' THEN 'Urology'
        WHEN '110' THEN 'Trauma and Orthopaedics'
        WHEN '120' THEN 'Ear Nose and Throat'
        WHEN '130' THEN 'Ophthalmology'
        WHEN '150' THEN 'Neurosurgery'
        WHEN '160' THEN 'Plastic Surgery'
        WHEN '180' THEN 'Emergency Medicine'
        WHEN '300' THEN 'General Internal Medicine'
        WHEN '301' THEN 'Gastroenterology'
        WHEN '302' THEN 'Endocrinology'
        WHEN '303' THEN 'Clinical Haematology'
        WHEN '320' THEN 'Cardiology'
        WHEN '326' THEN 'Acute Internal Medicine'
        WHEN '330' THEN 'Dermatology'
        WHEN '340' THEN 'Respiratory Medicine'
        WHEN '361' THEN 'Renal Medicine'
        WHEN '370' THEN 'Medical Oncology'
        WHEN '400' THEN 'Neurology'
        WHEN '410' THEN 'Rheumatology'
        WHEN '420' THEN 'Paediatrics'
        WHEN '430' THEN 'Geriatric Medicine'
        WHEN '501' THEN 'Obstetrics'
        WHEN '502' THEN 'Gynaecology'
        WHEN '560' THEN 'Midwifery'
        WHEN '710' THEN 'Adult Mental Illness'
        WHEN '800' THEN 'Clinical Oncology'
        ELSE CONCAT('Specialty ', o.Code)
    END                                                              AS Specialty_Name,

    CASE
        WHEN TRY_CAST(o.Code AS INT) BETWEEN 100 AND 199 THEN 'Surgical'
        WHEN TRY_CAST(o.Code AS INT) BETWEEN 300 AND 499 THEN 'Medical (incl. paediatrics)'
        WHEN TRY_CAST(o.Code AS INT) BETWEEN 500 AND 599 THEN 'Obstetrics and gynaecology'
        WHEN TRY_CAST(o.Code AS INT) BETWEEN 700 AND 799 THEN 'Mental health'
        WHEN TRY_CAST(o.Code AS INT) BETWEEN 800 AND 899 THEN 'Oncology and other'
        ELSE 'Other'
    END                                                              AS Specialty_Group,

    SUM(CASE WHEN o.Measure = 'FCE_SUM'           THEN o.Measure_Value_Num ELSE 0 END) AS Total_FCEs,
    SUM(CASE WHEN o.Measure = 'FAE_SUM'           THEN o.Measure_Value_Num ELSE 0 END) AS Total_FAEs,
    SUM(CASE WHEN o.Measure = 'FAE_EMERGENCY_Sum' THEN o.Measure_Value_Num ELSE 0 END) AS Emergency_FAEs,
    SUM(CASE WHEN o.Measure = 'FCE_BED_DAYS'      THEN o.Measure_Value_Num ELSE 0 END) AS Total_Bed_Days,

    ROUND(
        SUM(CASE WHEN o.Measure = 'FAE_EMERGENCY_Sum' THEN o.Measure_Value_Num ELSE 0 END) * 100.0 /
        NULLIF(SUM(CASE WHEN o.Measure = 'FAE_SUM' THEN o.Measure_Value_Num ELSE 0 END), 0),
    1) AS Emergency_Rate_Pct,

    ROUND(
        SUM(CASE WHEN o.Measure = 'FCE_BED_DAYS' THEN o.Measure_Value_Num ELSE 0 END) /
        NULLIF(SUM(CASE WHEN o.Measure = 'FCE_SUM' THEN o.Measure_Value_Num ELSE 0 END), 0),
    2) AS Bed_Days_per_FCE,

    -- Numeric MAX, so 99.5 does not sort above 100.2 as text would
    ROUND(MAX(CASE WHEN o.Measure = 'ELECDUR_CALC_MEAN' THEN o.Measure_Value_Num END), 1)
        AS Mean_Elective_Wait_Days

FROM HES.vw_Other o
WHERE o.Category = 'MAINSPEF'
  AND o.Code <> '&'
GROUP BY o.Code
HAVING SUM(CASE WHEN o.Measure = 'FCE_SUM' THEN o.Measure_Value_Num ELSE 0 END) > 0
ORDER BY Total_FCEs DESC;
-- 300 General Internal Medicine: 3,265,887 FCEs, 1,731,795 emergency FAEs, 2.65 bed days per FCE
-- 430 Geriatric Medicine: 1,111,302 FCEs, 5.89 bed days per FCE
```

---

## 21 — Provider Benchmarking Scorecard

```sql
/* ============================================================================
   BLOCK 21 — PROVIDER BENCHMARKING SCORECARD
   ============================================================================
   Purpose  : One row per provider with bed days per FCE and emergency rate,
              placed in a quadrant against the England figures. Use it to
              choose providers to look at more closely, not to judge them:
              case mix (for example specialist or independent providers)
              explains much of the variation.

   Note     : 573 providers have a published FCE count (16 are suppressed).
              England thresholds are read from the England rows, not typed in.

   Power BI page : Provider Benchmarking and Outliers
   ============================================================================ */

WITH England AS (
    SELECT
        SUM(CASE WHEN MEASURE = 'FCE_BED_DAYS' THEN MEASURE_VALUE_NUM ELSE 0 END) /
        NULLIF(SUM(CASE WHEN MEASURE = 'FCE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0)       AS Eng_BD_per_FCE,  -- 2.14
        SUM(CASE WHEN MEASURE = 'FAE_EMERGENCY_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END) * 100.0 /
        NULLIF(SUM(CASE WHEN MEASURE = 'FAE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0)       AS Eng_Emerg_Pct    -- 35.8
    FROM HES.vw_Planning
    WHERE IS_ENGLAND = 1 AND REPORTING_PERIOD = 2425
),
Providers AS (
    SELECT
        ORG_CODE                                                         AS Provider_Code,
        ORG_DESCRIPTION                                                  AS Provider_Name,
        SUM(CASE WHEN MEASURE = 'FCE_SUM'           THEN MEASURE_VALUE_NUM END) AS Total_FCEs,
        SUM(CASE WHEN MEASURE = 'FAE_SUM'           THEN MEASURE_VALUE_NUM END) AS Total_FAEs,
        SUM(CASE WHEN MEASURE = 'FAE_EMERGENCY_SUM' THEN MEASURE_VALUE_NUM END) AS Emergency_FAEs,
        SUM(CASE WHEN MEASURE = 'FCE_BED_DAYS'      THEN MEASURE_VALUE_NUM END) AS Total_Bed_Days,
        SUM(CASE WHEN MEASURE = 'FCE_DAY'           THEN MEASURE_VALUE_NUM END) AS Day_Case_FCEs
    FROM HES.vw_Planning
    WHERE IS_PROVIDER = 1
      AND REPORTING_PERIOD = 2425
    GROUP BY ORG_CODE, ORG_DESCRIPTION
),
Scored AS (
    SELECT
        p.*,
        ROUND(p.Emergency_FAEs * 100.0 / NULLIF(p.Total_FAEs, 0), 1)   AS Emergency_Rate_Pct,
        ROUND(p.Day_Case_FCEs  * 100.0 / NULLIF(p.Total_FCEs, 0), 1)   AS Day_Case_Rate_Pct,
        ROUND(p.Total_Bed_Days * 1.0   / NULLIF(p.Total_FCEs, 0), 2)   AS Bed_Days_per_FCE,
        e.Eng_BD_per_FCE,
        e.Eng_Emerg_Pct
    FROM Providers p
    CROSS JOIN England e
    WHERE p.Total_FCEs IS NOT NULL       -- published FCE count (573 providers)
)
SELECT
    Provider_Code,
    Provider_Name,
    Total_FCEs,
    Emergency_FAEs,
    Total_Bed_Days,
    Day_Case_FCEs,
    Emergency_Rate_Pct,
    Day_Case_Rate_Pct,
    Bed_Days_per_FCE,
    ROUND(Bed_Days_per_FCE - Eng_BD_per_FCE, 2)                      AS Bed_Days_per_FCE_vs_England,
    CASE
        WHEN Bed_Days_per_FCE IS NULL OR Emergency_Rate_Pct IS NULL
            THEN 'Not classified (suppressed values)'
        WHEN Bed_Days_per_FCE >  Eng_BD_per_FCE AND Emergency_Rate_Pct >  Eng_Emerg_Pct
            THEN 'Q1: High bed days + high emergency'
        WHEN Bed_Days_per_FCE >  Eng_BD_per_FCE
            THEN 'Q2: High bed days + low emergency'
        WHEN Emergency_Rate_Pct > Eng_Emerg_Pct
            THEN 'Q3: Low bed days + high emergency'
        ELSE     'Q4: Low bed days + low emergency'
    END                                                              AS Provider_Quadrant
FROM Scored
ORDER BY Total_FCEs DESC;
-- 573 rows. Largest: University Hospitals Birmingham (RRK-X, 462,875 FCEs)
```

---

## 22 — Composite KPIs

```sql
/* ============================================================================
   BLOCK 22 — COMPOSITE KPIs IN ONE QUERY
   ============================================================================
   Purpose  : Ratio KPIs for England in a single row, for a scorecard.

   Values   : FCEs per bed day 0.466 · emergency FAEs per 100 FCEs 29.3 ·
              waiting list to planned ratio 2.78 · long-wait severity score
              0.181 (same formula as Block 6) · zero bed day spells:
              elective 220,081, emergency 2,430,157.
              None of these has a national target; use them to compare
              organisations or years.
   ============================================================================ */

WITH BaseMetrics AS (
    SELECT
        SUM(CASE WHEN MEASURE = 'FCE_SUM'            THEN MEASURE_VALUE_NUM ELSE 0 END) AS FCEs,
        SUM(CASE WHEN MEASURE = 'FAE_EMERGENCY_SUM'  THEN MEASURE_VALUE_NUM ELSE 0 END) AS Emergency,
        SUM(CASE WHEN MEASURE = 'FAE_WAITLIST_SUM'   THEN MEASURE_VALUE_NUM ELSE 0 END) AS WaitList,
        SUM(CASE WHEN MEASURE = 'FAE_PLANNED_SUM'    THEN MEASURE_VALUE_NUM ELSE 0 END) AS Planned,
        SUM(CASE WHEN MEASURE = 'FCE_BED_DAYS'       THEN MEASURE_VALUE_NUM ELSE 0 END) AS BedDays,
        SUM(CASE WHEN MEASURE IN ('UNDER_1MONTH_Sum','MONTHS1_2_Sum','MONTHS2_3_Sum','MONTHS3_6_Sum',
                                  'MONTHS6_9_Sum','MONTHS9_12_Sum','MONTHS12_18_Sum','MONTHS18_ABOVE_Sum')
                 THEN MEASURE_VALUE_NUM ELSE 0 END)                                    AS RecordedWait,
        SUM(CASE WHEN MEASURE IN ('MONTHS6_9_Sum','MONTHS9_12_Sum')
                 THEN MEASURE_VALUE_NUM ELSE 0 END)                                    AS M6_12,
        SUM(CASE WHEN MEASURE = 'MONTHS12_18_Sum'    THEN MEASURE_VALUE_NUM ELSE 0 END) AS M12_18,
        SUM(CASE WHEN MEASURE = 'MONTHS18_ABOVE_Sum' THEN MEASURE_VALUE_NUM ELSE 0 END) AS M18_Plus,
        SUM(CASE WHEN MEASURE = 'SES_ELECTIVE_NDC_ZEPIDUR'  THEN MEASURE_VALUE_NUM ELSE 0 END) AS SES_Elective,
        SUM(CASE WHEN MEASURE = 'SES_EMERGENCY_NDC_ZEPIDUR' THEN MEASURE_VALUE_NUM ELSE 0 END) AS SES_Emergency
    FROM HES.vw_Planning
    WHERE IS_ENGLAND = 1 AND REPORTING_PERIOD = 2425
)
SELECT
    ROUND(FCEs * 1.0 / NULLIF(BedDays, 0), 3)                       AS FCEs_per_Bed_Day,            -- 0.466
    ROUND(Emergency * 100.0 / NULLIF(FCEs, 0), 1)                   AS Emergency_per_100_FCEs,      -- 29.3
    ROUND(WaitList * 1.0 / NULLIF(Planned, 0), 2)                   AS WaitingList_to_Planned_Ratio, -- 2.78
    ROUND((M18_Plus * 3 + M12_18 * 2 + M6_12) * 1.0 / NULLIF(RecordedWait, 0), 3)
                                                                     AS Long_Wait_Severity_Score,    -- 0.181
    SES_Elective                                                     AS Zero_Bed_Day_Elective_Spells,  -- 220,081
    SES_Emergency                                                    AS Zero_Bed_Day_Emergency_Spells  -- 2,430,157
FROM BaseMetrics;
```

---

## 23 — Deprivation FCE Uplift

```sql
/* ============================================================================
   BLOCK 23 — FCE UPLIFT BY DECILE AGAINST THE LEAST DEPRIVED
   ============================================================================
   Purpose  : How many more FCEs each decile has than the least deprived
              decile, with a running total.

   Insight  : The most deprived decile has 27.8% more FCEs than the least
              deprived. The nine other deciles together have 2.68M more FCEs
              than they would at the least deprived decile's level. Crude
              counts, not age-standardised, so part of the gap reflects age
              structure rather than deprivation.

   Power BI measure : Deprivation FCE Uplift %
   ============================================================================ */

WITH DecileBase AS (
    SELECT
        Code,
        IMD_SORT_ORDER,
        SUM(CASE WHEN Measure = 'FCE_SUM' THEN Measure_Value_Num ELSE 0 END) AS FCEs
    FROM HES.vw_Other
    WHERE Category = 'IMD_Decile' AND IMD_SORT_ORDER < 99
    GROUP BY Code, IMD_SORT_ORDER
),
LeastDeprivedBaseline AS (
    SELECT FCEs AS Baseline_FCEs
    FROM DecileBase
    WHERE IMD_SORT_ORDER = 10
)
SELECT
    d.Code                               AS IMD_Decile,
    d.IMD_SORT_ORDER,
    d.FCEs,
    b.Baseline_FCEs,
    d.FCEs - b.Baseline_FCEs             AS Excess_FCEs_vs_Least_Deprived,
    ROUND((d.FCEs - b.Baseline_FCEs) * 100.0 / NULLIF(b.Baseline_FCEs, 0), 1)
        AS FCE_Uplift_Pct,               -- most deprived 27.8
    SUM(d.FCEs - b.Baseline_FCEs) OVER (ORDER BY d.IMD_SORT_ORDER
                                        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
        AS Cumulative_Excess_FCEs        -- 2,679,497 at decile 10
FROM DecileBase d
CROSS JOIN LeastDeprivedBaseline b
ORDER BY d.IMD_SORT_ORDER;
```

---

## 24 — Length of Stay Analysis

```sql
/* ============================================================================
   BLOCK 24 — LENGTH OF STAY ANALYSIS
   ============================================================================
   Purpose  : The skew in length of stay, and bed days per overnight FCE.

   Insight  : Mean length of stay 4.69 days vs median 1 day. Day cases have
              no overnight stay, so all 48.4M bed days belong to the 13.9M
              ordinary (overnight) FCEs: 3.48 bed days each. Report the median
              with the mean, because a minority of long stays sets the mean.

   Power BI measures : Mean Length of Stay (Days), Bed Days per FCE
   ============================================================================ */

SELECT
    MAX(CASE WHEN MEASURE = 'SPELDUR_CALC_Mean'   THEN MEASURE_VALUE_NUM END)
        AS Mean_LOS_Days,                -- 4.69

    MAX(CASE WHEN MEASURE = 'SPELDUR_CALC_Median' THEN MEASURE_VALUE_NUM END)
        AS Median_LOS_Days,              -- 1

    ROUND(
        MAX(CASE WHEN MEASURE = 'SPELDUR_CALC_Mean'   THEN MEASURE_VALUE_NUM END) /
        NULLIF(MAX(CASE WHEN MEASURE = 'SPELDUR_CALC_Median' THEN MEASURE_VALUE_NUM END), 0),
    2) AS LOS_Mean_Median_Ratio,         -- 4.69

    ROUND(
        SUM(CASE WHEN MEASURE = 'FCE_BED_DAYS' THEN MEASURE_VALUE_NUM ELSE 0 END) /
        NULLIF(SUM(CASE WHEN MEASURE = 'FCE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    2) AS Bed_Days_per_FCE,              -- 2.14 (all FCEs)

    ROUND(
        SUM(CASE WHEN MEASURE = 'FCE_BED_DAYS' THEN MEASURE_VALUE_NUM ELSE 0 END) /
        NULLIF(SUM(CASE WHEN MEASURE = 'FCE_ORDINARY' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    2) AS Bed_Days_per_Ordinary_FCE      -- 3.48 (overnight FCEs only)

FROM HES.vw_Planning
WHERE IS_ENGLAND = 1
  AND REPORTING_PERIOD = 2425;
```

---

## 25 — Day Case Sensitivity

```sql
/* ============================================================================
   BLOCK 25 — DAY CASE SENSITIVITY (SQL only; not a model measure)
   ============================================================================
   Purpose  : Illustrates how many bed days would be released if more FCEs
              were day cases.

   Caveat   : The 38.4% day case rate covers all FCEs, including emergencies
              and medical admissions that cannot be day cases. There is no
              all-FCE day case target, and procedure-level targets such as
              80% or 85% for specific operations do not apply to it. Each
              converted FCE is assumed to save the national average of 3.48
              bed days per ordinary FCE. Real conversions are short-stay
              cases that save less, so treat the results as upper bounds.
   ============================================================================ */

WITH Base AS (
    SELECT
        SUM(CASE WHEN MEASURE = 'FCE_SUM'      THEN MEASURE_VALUE_NUM ELSE 0 END) AS FCEs,
        SUM(CASE WHEN MEASURE = 'FCE_DAY'      THEN MEASURE_VALUE_NUM ELSE 0 END) AS DayCases,
        SUM(CASE WHEN MEASURE = 'FCE_ORDINARY' THEN MEASURE_VALUE_NUM ELSE 0 END) AS Ordinary,
        SUM(CASE WHEN MEASURE = 'FCE_BED_DAYS' THEN MEASURE_VALUE_NUM ELSE 0 END) AS BedDays
    FROM HES.vw_Planning
    WHERE IS_ENGLAND = 1 AND REPORTING_PERIOD = 2425
),
Scenarios AS (
    SELECT Extra_Points
    FROM (VALUES (1), (2), (5), (10)) AS s(Extra_Points)
)
SELECT
    s.Extra_Points                                                   AS Extra_Day_Case_Points,
    ROUND(b.DayCases * 100.0 / b.FCEs + s.Extra_Points, 1)           AS Scenario_Day_Case_Rate_Pct,
    ROUND(b.FCEs * s.Extra_Points / 100.0, 0)                        AS FCEs_Converted,
    ROUND(b.FCEs * s.Extra_Points / 100.0 * (b.BedDays / b.Ordinary), 0)
                                                                     AS Bed_Days_Released_Upper_Bound,
    -- Equivalent beds at 100% occupancy all year
    ROUND(b.FCEs * s.Extra_Points / 100.0 * (b.BedDays / b.Ordinary) / 365, 0)
                                                                     AS Equivalent_Beds
FROM Base b
CROSS JOIN Scenarios s
ORDER BY s.Extra_Points;
-- +1 point: 225,556 FCEs, up to 785,000 bed days (about 2,150 beds)
```

---

## 26 — Mental Health in HES APC

```sql
/* ============================================================================
   BLOCK 26 — MENTAL HEALTH ADMISSIONS IN HES ADMITTED PATIENT CARE
   ============================================================================
   Purpose  : Shows how small mental health is in this dataset, and why.

   Insight  : 135,157 FAEs with a primary diagnosis in F00-F99 (0.73% of all
              admissions). Most NHS mental health inpatient activity is
              reported to the Mental Health Services Data Set (MHSDS), not HES
              APC, so this is a coverage gap, not the true level of need.
              Neoplasms have 18.6 times as many HES admissions.

   Power BI measure : Mental Health Admissions (F00-F99)
   ============================================================================ */

SELECT
    SUM(CASE WHEN MEASURE = 'F00_F99' THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Mental_Health_FAEs,           -- 135,157

    ROUND(
        SUM(CASE WHEN MEASURE = 'F00_F99' THEN MEASURE_VALUE_NUM ELSE 0 END) * 100.0 /
        NULLIF(SUM(CASE WHEN MEASURE = 'FAE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    2) AS Mental_Health_Pct_Of_FAEs,     -- 0.73

    SUM(CASE WHEN MEASURE = 'C00_D48' THEN MEASURE_VALUE_NUM ELSE 0 END)
        AS Neoplasm_FAEs,                -- 2,517,314

    ROUND(
        SUM(CASE WHEN MEASURE = 'C00_D48' THEN MEASURE_VALUE_NUM ELSE 0 END) * 1.0 /
        NULLIF(SUM(CASE WHEN MEASURE = 'F00_F99' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    1) AS Neoplasm_to_MH_Ratio,          -- 18.6

    'See MHSDS: https://digital.nhs.uk/data-and-information/data-collections-and-data-sets/data-sets/mental-health-services-data-set'
        AS Data_Source_For_Full_MH_Picture

FROM HES.vw_Planning
WHERE IS_ENGLAND = 1
  AND REPORTING_PERIOD = 2425;
```

---

## 27 — Patients Aged 75+

```sql
/* ============================================================================
   BLOCK 27 — PATIENTS AGED 75+
   ============================================================================
   Purpose  : Scale of activity for patients aged 75 and over.

   Insight  : 6,211,987 FCEs (27.5%) are for patients aged 75+. The 75–79
              band (2,276,417) is the largest single age band. The planning
              file has no bed days or length of stay by age, so it cannot
              show this group's share of bed days.

   Power BI measures : FCEs Aged 75 Plus, FCEs Aged 75 Plus %,
                       FCEs Under 16, FCEs Aged 16 to 64
   ============================================================================ */

SELECT
    SUM(CASE WHEN MEASURE IN ('Age_75_79_Sum','Age_80_84_Sum',
                              'Age_85_89_Sum','Age_90_Over_Sum')
             THEN MEASURE_VALUE_NUM ELSE 0 END)                      AS FCEs_75_Plus,     -- 6,211,987

    SUM(CASE WHEN MEASURE = 'Age_75_79_Sum'   THEN MEASURE_VALUE_NUM ELSE 0 END) AS FCEs_75_to_79,   -- 2,276,417
    SUM(CASE WHEN MEASURE = 'Age_80_84_Sum'   THEN MEASURE_VALUE_NUM ELSE 0 END) AS FCEs_80_to_84,   -- 1,803,549
    SUM(CASE WHEN MEASURE = 'Age_85_89_Sum'   THEN MEASURE_VALUE_NUM ELSE 0 END) AS FCEs_85_to_89,   -- 1,322,476
    SUM(CASE WHEN MEASURE = 'Age_90_Over_Sum' THEN MEASURE_VALUE_NUM ELSE 0 END) AS FCEs_90_Plus,    -- 809,545

    ROUND(
        SUM(CASE WHEN MEASURE IN ('Age_75_79_Sum','Age_80_84_Sum',
                                  'Age_85_89_Sum','Age_90_Over_Sum')
                 THEN MEASURE_VALUE_NUM ELSE 0 END) * 100.0 /
        NULLIF(SUM(CASE WHEN MEASURE = 'FCE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0),
    1) AS Pct_75_Plus_Of_FCEs,           -- 27.5

    SUM(CASE WHEN MEASURE IN ('Age_0_Sum','Age_1_4_Sum','Age_5_9_Sum',
                              'Age_10_14_Sum','Age_15_Sum')
             THEN MEASURE_VALUE_NUM ELSE 0 END)                      AS FCEs_Under_16,    -- 2,051,973

    SUM(CASE WHEN MEASURE IN ('Age_16_Sum','Age_17_Sum','Age_18_Sum','Age_19_Sum',
                              'Age_20_24_Sum','Age_25_29_Sum','Age_30_34_Sum',
                              'Age_35_39_Sum','Age_40_44_Sum','Age_45_49_Sum',
                              'Age_50_54_Sum','Age_55_59_Sum','Age_60_64_Sum')
             THEN MEASURE_VALUE_NUM ELSE 0 END)                      AS FCEs_16_to_64     -- 10,325,007

FROM HES.vw_Planning
WHERE IS_ENGLAND = 1
  AND REPORTING_PERIOD = 2425;
```

---

## 28 — Year-on-Year Trend Framework

```sql
/* ============================================================================
   BLOCK 28 — YEAR-ON-YEAR TREND FRAMEWORK
   ============================================================================
   Purpose  : Ready for more years of data. With only FY 2024/25 loaded it
              returns one row, and the previous-year columns are NULL.
              Load earlier years into dbo.HES_Planning with
              REPORTING_PERIOD = 2324 (FY 2023/24), 2223 (FY 2022/23), etc.
              Check that measure codes have not changed between releases.

   Questions to track : Is the day case rate changing? Are 18m+ waits
              falling? Is the emergency rate stable?
   ============================================================================ */

WITH Yearly AS (
    SELECT
        REPORTING_PERIOD,
        MAX(NHS_FINANCIAL_YEAR)                                                      AS NHS_Financial_Year,
        SUM(CASE WHEN MEASURE = 'FCE_SUM'            THEN MEASURE_VALUE_NUM ELSE 0 END) AS Total_FCEs,
        SUM(CASE WHEN MEASURE = 'FAE_SUM'            THEN MEASURE_VALUE_NUM ELSE 0 END) AS Total_FAEs,
        SUM(CASE WHEN MEASURE = 'FAE_EMERGENCY_SUM'  THEN MEASURE_VALUE_NUM ELSE 0 END) AS Emergency_FAEs,
        SUM(CASE WHEN MEASURE = 'FCE_DAY'            THEN MEASURE_VALUE_NUM ELSE 0 END) AS Day_Case_FCEs,
        SUM(CASE WHEN MEASURE = 'MONTHS18_ABOVE_Sum' THEN MEASURE_VALUE_NUM ELSE 0 END) AS Waited_18m_Plus,
        MAX(CASE WHEN MEASURE = 'ELECDUR_CALC_Mean'  THEN MEASURE_VALUE_NUM END)        AS Mean_Elective_Wait_Days
    FROM HES.vw_Planning
    WHERE IS_ENGLAND = 1
    GROUP BY REPORTING_PERIOD
)
SELECT
    REPORTING_PERIOD,
    NHS_Financial_Year,
    Total_FCEs,
    Emergency_FAEs,
    Waited_18m_Plus,
    ROUND(Mean_Elective_Wait_Days, 1)                                AS Mean_Elective_Wait_Days,
    ROUND(Emergency_FAEs * 100.0 / NULLIF(Total_FAEs, 0), 1)         AS Emergency_Rate_Pct,
    ROUND(Day_Case_FCEs  * 100.0 / NULLIF(Total_FCEs, 0), 1)         AS Day_Case_Rate_Pct,
    LAG(Total_FCEs) OVER (ORDER BY REPORTING_PERIOD)                 AS Prev_Year_FCEs,
    Total_FCEs - LAG(Total_FCEs) OVER (ORDER BY REPORTING_PERIOD)    AS YoY_FCE_Change,
    ROUND((Total_FCEs - LAG(Total_FCEs) OVER (ORDER BY REPORTING_PERIOD)) * 100.0 /
          NULLIF(LAG(Total_FCEs) OVER (ORDER BY REPORTING_PERIOD), 0), 1) AS YoY_FCE_Change_Pct
FROM Yearly
ORDER BY REPORTING_PERIOD;
```

---

## 29 — Data Quality Report

```sql
/* ============================================================================
   BLOCK 29 — DATA QUALITY ASSESSMENT ACROSS THE FOUR TABLES
   ============================================================================
   Purpose  : Row counts, suppressed cells, empty cells and other
              non-numeric values for each raw table. Run it after every load,
              before refreshing Power BI.

   Expected : Planning 66,323 rows, 5,231 suppressed (7.89%)
              Other      27,969 rows, 0 suppressed
              Procedures 369,250 rows, 143 suppressed (0.04%)
              Diagnoses  508,002 rows, 433 suppressed (0.09%), 154 empty
                         (IMD decile attributes; they load as NULL)
              Other non-numeric values: 0 in every table.
              Not covered here: ethnicity not stated (13.0%, Block 13) and the
              provider tab's ~7% suppression (1,832 of 25,671 cells), which the
              Power BI model reports.

   Power BI measures : Planning Rows, Suppressed Values, Suppression Rate %,
                       Breakdown / Procedure / Diagnosis Suppression Rate %
   ============================================================================ */

SELECT
    'HES_Planning'                                                   AS Table_Name,
    COUNT(*)                                                         AS Total_Rows,
    SUM(CASE WHEN MEASURE_VALUE = '*' THEN 1 ELSE 0 END)             AS Suppressed_Cells,
    ROUND(SUM(CASE WHEN MEASURE_VALUE = '*' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2)
                                                                     AS Suppression_Rate_Pct,
    SUM(CASE WHEN MEASURE_VALUE IS NULL OR LTRIM(RTRIM(MEASURE_VALUE)) = '' THEN 1 ELSE 0 END)
                                                                     AS Empty_Cells,
    SUM(CASE WHEN MEASURE_VALUE <> '*' AND TRY_CAST(MEASURE_VALUE AS DECIMAL(18,4)) IS NULL
             THEN 1 ELSE 0 END)                                      AS Other_Non_Numeric,
    COUNT(DISTINCT MEASURE)                                          AS Distinct_Measures
FROM dbo.HES_Planning

UNION ALL
SELECT
    'HES_Other',
    COUNT(*),
    SUM(CASE WHEN Measure_Value = '*' THEN 1 ELSE 0 END),
    ROUND(SUM(CASE WHEN Measure_Value = '*' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2),
    SUM(CASE WHEN Measure_Value IS NULL OR LTRIM(RTRIM(Measure_Value)) = '' THEN 1 ELSE 0 END),
    SUM(CASE WHEN Measure_Value <> '*' AND TRY_CAST(Measure_Value AS DECIMAL(18,4)) IS NULL
             THEN 1 ELSE 0 END),
    COUNT(DISTINCT Measure)
FROM dbo.HES_Other

UNION ALL
SELECT
    'HES_Procedures',
    COUNT(*),
    SUM(CASE WHEN [Measure Value] = '*' THEN 1 ELSE 0 END),
    ROUND(SUM(CASE WHEN [Measure Value] = '*' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2),
    SUM(CASE WHEN [Measure Value] IS NULL OR LTRIM(RTRIM([Measure Value])) = '' THEN 1 ELSE 0 END),
    SUM(CASE WHEN [Measure Value] <> '*' AND TRY_CAST([Measure Value] AS DECIMAL(18,4)) IS NULL
             THEN 1 ELSE 0 END),
    COUNT(DISTINCT Measure)
FROM dbo.HES_Procedures

UNION ALL
SELECT
    'HES_Diagnoses',
    COUNT(*),
    SUM(CASE WHEN [Value] = '*' THEN 1 ELSE 0 END),
    ROUND(SUM(CASE WHEN [Value] = '*' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2),
    SUM(CASE WHEN [Value] IS NULL OR LTRIM(RTRIM([Value])) = '' THEN 1 ELSE 0 END),
    SUM(CASE WHEN [Value] <> '*' AND TRY_CAST([Value] AS DECIMAL(18,4)) IS NULL
             THEN 1 ELSE 0 END),
    COUNT(DISTINCT Attribute)
FROM dbo.HES_Diagnoses

ORDER BY Total_Rows DESC;
```

---

## 30 — Executive Summary Stored Procedure

```sql
/* ============================================================================
   BLOCK 30 — EXECUTIVE SUMMARY STORED PROCEDURE
   ============================================================================
   Purpose  : One stored procedure that returns the headline KPIs, for SSRS,
              scheduled reports or an API.

   Usage    : EXEC HES.usp_ExecutiveSummary @Period = 2425;

   Returns  : Four result sets:
              (1) Core activity
              (2) Emergency and waits
              (3) Long waits
              (4) Equity (deprivation and ethnicity). The HES_Other file has
                  no REPORTING_PERIOD column, so result set 4 always reflects
                  the year that is loaded.
   ============================================================================ */

CREATE OR ALTER PROCEDURE HES.usp_ExecutiveSummary
    @Period INT = 2425      -- default: FY 2024/25
AS
BEGIN
    SET NOCOUNT ON;

    -- Result set 1: core activity
    SELECT
        'Core Activity'                                                   AS Category,
        SUM(CASE WHEN MEASURE = 'FCE_SUM'      THEN MEASURE_VALUE_NUM ELSE 0 END) AS Total_FCEs,
        SUM(CASE WHEN MEASURE = 'FAE_SUM'      THEN MEASURE_VALUE_NUM ELSE 0 END) AS Total_FAEs,
        SUM(CASE WHEN MEASURE = 'FCE_BED_DAYS' THEN MEASURE_VALUE_NUM ELSE 0 END) AS Total_Bed_Days,
        ROUND(SUM(CASE WHEN MEASURE = 'FCE_DAY' THEN MEASURE_VALUE_NUM ELSE 0 END) * 100.0 /
              NULLIF(SUM(CASE WHEN MEASURE = 'FCE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0), 1)
            AS Day_Case_Rate_Pct,
        ROUND(SUM(CASE WHEN MEASURE = 'FCE_BED_DAYS' THEN MEASURE_VALUE_NUM ELSE 0 END) /
              NULLIF(SUM(CASE WHEN MEASURE = 'FCE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0), 2)
            AS Bed_Days_per_FCE
    FROM HES.vw_Planning
    WHERE IS_ENGLAND = 1 AND REPORTING_PERIOD = @Period;

    -- Result set 2: emergency and waits
    SELECT
        'Emergency & Wait'                                                AS Category,
        SUM(CASE WHEN MEASURE = 'FAE_EMERGENCY_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END)
            AS Emergency_Admissions,
        ROUND(SUM(CASE WHEN MEASURE = 'FAE_EMERGENCY_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END) * 100.0 /
              NULLIF(SUM(CASE WHEN MEASURE = 'FAE_SUM' THEN MEASURE_VALUE_NUM ELSE 0 END), 0), 1)
            AS Emergency_Rate_Pct,
        ROUND(MAX(CASE WHEN MEASURE = 'ELECDUR_CALC_Mean' THEN MEASURE_VALUE_NUM END), 1) AS Mean_Wait_Days,
        MAX(CASE WHEN MEASURE = 'ELECDUR_CALC_Median'     THEN MEASURE_VALUE_NUM END)     AS Median_Wait_Days,
        ROUND(MAX(CASE WHEN MEASURE = 'SPELDUR_CALC_Mean' THEN MEASURE_VALUE_NUM END), 2) AS Mean_LOS_Days
    FROM HES.vw_Planning
    WHERE IS_ENGLAND = 1 AND REPORTING_PERIOD = @Period;

    -- Result set 3: long waits
    SELECT
        'Long Waits'                                                      AS Category,
        SUM(CASE WHEN MEASURE = 'MONTHS18_ABOVE_Sum' THEN MEASURE_VALUE_NUM ELSE 0 END) AS Waited_18m_Plus,
        SUM(CASE WHEN MEASURE = 'MONTHS12_18_Sum'    THEN MEASURE_VALUE_NUM ELSE 0 END) AS Waited_12_to_18m,
        SUM(CASE WHEN MEASURE IN ('MONTHS6_9_Sum','MONTHS9_12_Sum',
                                  'MONTHS12_18_Sum','MONTHS18_ABOVE_Sum')
                 THEN MEASURE_VALUE_NUM ELSE 0 END)                       AS Long_Waits_6m_Plus,
        ROUND(SUM(CASE WHEN MEASURE = 'MONTHS18_ABOVE_Sum' THEN MEASURE_VALUE_NUM ELSE 0 END) * 100.0 /
              NULLIF(SUM(CASE WHEN MEASURE IN ('MONTHS6_9_Sum','MONTHS9_12_Sum',
                                               'MONTHS12_18_Sum','MONTHS18_ABOVE_Sum')
                              THEN MEASURE_VALUE_NUM ELSE 0 END), 0), 1)  AS Pct_18m_Of_6m_Plus
    FROM HES.vw_Planning
    WHERE IS_ENGLAND = 1 AND REPORTING_PERIOD = @Period;

    -- Result set 4: equity. Each ratio filters its own category, so the
    -- IMD and ethnicity rows are never added together.
    SELECT
        'Health Equity'                                                   AS Category,
        ROUND(
            SUM(CASE WHEN Category = 'IMD_Decile' AND Code = 'Most deprived 10%'
                      AND Measure = 'FAE_EMERGENCY_Sum' THEN Measure_Value_Num ELSE 0 END) * 1.0 /
            NULLIF(SUM(CASE WHEN Category = 'IMD_Decile' AND Code = 'Least deprived 10%'
                             AND Measure = 'FAE_EMERGENCY_Sum' THEN Measure_Value_Num ELSE 0 END), 0), 2)
            AS Deprivation_Emergency_Ratio,   -- 1.60
        ROUND(
            SUM(CASE WHEN Category = 'ETHNICITY' AND Code IN ('Not stated','Not known')
                      AND Measure = 'FCE_SUM' THEN Measure_Value_Num ELSE 0 END) * 100.0 /
            NULLIF(SUM(CASE WHEN Category = 'ETHNICITY' AND Measure = 'FCE_SUM'
                            THEN Measure_Value_Num ELSE 0 END), 0), 1)
            AS Ethnicity_Not_Stated_Rate_Pct  -- 13.0
    FROM HES.vw_Other
    WHERE Category IN ('IMD_Decile','ETHNICITY');

END;
GO

-- Run all board KPIs:
--   EXEC HES.usp_ExecutiveSummary @Period = 2425;
--
-- NHS data source:
--   https://digital.nhs.uk/data-and-information/publications/statistical/hospital-admitted-patient-care-activity
```

---

*NHS HES T-SQL Analytics Reference · 30 blocks · FY 2024/25 · England*
*Data: https://digital.nhs.uk/data-and-information/publications/statistical/hospital-admitted-patient-care-activity*
*Licence: Open Government Licence v3.0*
