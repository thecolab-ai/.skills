# Cricsheet

- Primary source: https://cricsheet.org/downloads/
- Data licence: Open Data Commons Attribution License 1.0
- Authentication: none
- Last verified: 2026-12-23

The downloads table links new_zealand and ssm archives split by gender.
Read the ZIP index in memory and require its count and IDs to match all
JSON members. Read only the filtered match files, checking the team pair,
format, gender and first date against the index. Use the source outcome
directly. The index has no pagination. A missing result or invalid filter
exits 2, blocked requests 4, network failures 5 and bad data 6.

Dates represent days of play at each venue, without a clock time. The
newest start date can lag the last day of a Test. Historical coverage
varies by competition and gender. Missing records leave the result unknown.
