# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/Short_Term_PASA_Reports/
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-26

Use the highest run timestamp then serial from the unpaged directory. Match the CSV header, serial and run. Warn after 90 minutes and reject data issued more than 5 minutes ahead. Check the end record count, all five regions and 288 consecutive half hours per region before filtering. The report ZIP is bounded to 3 MB, its single matching CSV to 20 MB.

See AEMO [Short Term PASA Procedures](https://www.aemo.com.au/-/media/files/electricity/nem/planning_and_forecasting/pasa/st-pasa-procedure.pdf) and [Electricity Data Model 5.6](https://tech-specs.docs.public.aemo.com.au/Content/TSP_EMMSDM56_Nov2025/EMMS_DM5.6_Nov_2025_v2.02_Markup.pdf). Extract STPASA REGIONSOLUTION version 7, run type LOR. Use SURPLUSRESERVE, LORCONDITION and CALCULATEDLOR1LEVEL and CALCULATEDLOR2LEVEL. RESERVECONDITION is a different field. The modelled code is returned directly, including zero.

DEMAND10, DEMAND50 and DEMAND90 appear as `demand_poe10_mw`, `demand_poe50_mw` and `demand_poe90_mw` respectively. See [AEMO's probability of exceedance definitions](https://tech-specs.docs.public.aemo.com.au/Content/TSP_EMMSDM56_Nov2025/Electricity_Data_Model_v.htm). Blank or absent demand fields return null. The summary shows demand at the lowest valid reserve interval.

Malformed demand values also return null, with counts by column in `meta.invalid_fields` and a warning. A missing or malformed demand value leaves valid reserve measurements and LOR codes in the daily calculation.

In JSON, latest_data is the CSV issue time. Returned counts requested summary or interval rows. The AEMO 23 December 2026 23:00 AEST fixture retains selected columns of the first five region rows, with the footer recounted. Tests expand the horizon synthetically and simulate nonzero codes.

A verified header-only report with a matching footer means coverage is unknown. A missing table, unexpected version, mixed run, duplicate key, broken record count or unexplained gap fails validation. For isolated bad records, `meta.skipped_count` and `meta.skipped` identify the excluded rows, `complete` is false and `total` counts usable region intervals. A selection with only invalid records fails.
