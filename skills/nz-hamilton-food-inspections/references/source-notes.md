# Source notes

- Primary owner: Hamilton City Council
- Primary source: https://services1.arcgis.com/R6s0QqCMQdwKY6yp/arcgis/rest/services/Food_Premise_Verification/FeatureServer/0
- Data licence: CC BY 4.0, Hamilton City Council
- Declared outbound hosts: services1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

Items: https://www.arcgis.com/home/item.html?id=3cba290b4e7e457e83830a46c4051c92 (3,323 premises) and
https://www.arcgis.com/home/item.html?id=a570cb2be81c4c3a9f058d14eb045b0e (26,941 actions). Both say
"This work is licensed under a Creative Commons Attribution 4.0 International License".

- `Account_Number` joins to `Food_Premise_Account_Number`, as the council's own notes say.
- **Dates are New Zealand clock time stored as if it were UTC.** Read without conversion, inspections in
  six sampled years fall between 7 am and 5 pm on weekdays. Converted, they fall at night and on
  weekends. So the stored calendar date is used as it is.
- Only actions with a `Completed_Date` are read. Others are planned visits with no result.
- 19 actions have a completed date in 1899, a blank from an old system. It is given as null and listed last.
- In some records the inspection date is after the completed date. Both are given, with a warning.
- Actions treated as paperwork, unless they carry a result of their own: application lodged, audit
  appointment letter, mentoring, request for advice, issue approval.
- "Regist. Authority Intervention" is listed in `history`, often next to an unacceptable audit. The
  source does not say what was done. One that was only closed states no result, so it is not `latest`.
- Eight names hold an apostrophe inside a word or after one letter, such as Xi'An Food Bar. The service
  is asked for both spellings.
- Account 272.1900.00000002.001 is listed twice. Repeats of the same name are merged.
- 453 premises have no type. One test record has no status.
- NZBN, registration numbers and staff codes are left out, and the tables hold no addresses.

## Errors and output

Exit 2 is a bad argument, 4 blocked or rate limited, 5 source unavailable, 6 changed source.
With `--json` an error is one object with `error.code`, `error.type` and `error.message`, and
`error.retry_after` when the service names a wait. `scripts/arcgis.py` holds the layer reader,
`scripts/provenance.py` the envelopes, `scripts/fake_arcgis.py` the offline stand-in for tests.

The service's `robots.txt` answered HTTP 403 "Invalid URL" and the queries answered without a key.
[Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) bar systematic harvesting,
so keep to the lookups a person asked for.
