# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/paid-parental-leave/working-out-your-entitlement/employees
- Data licence: © Crown copyright, Inland Revenue, CC BY 4.0 with exceptions
- Declared outbound hosts: www.ird.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Each request reads one unpaged public schedule. Use only the lists explicitly labelled as weekly before-tax limits. Worked examples on the same page contain other figures. Fixtures retain the lists and page update stamp. Amounts are decimal strings normalised to cents.

Require consecutive annual periods from July 2022 through the latest published period. Check that the self-employed limits cover the same dates. Reject unexplained gaps and future page updates. Isolate bad entries,
omit periods lacking a usable limit and report the skipped entries. An
unverifiable date on a partial schedule exits 6. Both fixtures include
adapted examples of the multiple births and mixed income paragraphs. Warn when the schedule expires or the update is over 400 days old. These are local checks, not a publication guarantee.

JSON reports total usable periods and the number returned. Invalid or uncovered dates exit 2, access refusals 4, network failures 5 and changed data 6. Errors have empty results.
