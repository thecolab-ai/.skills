# Source notes

- Primary owner: Herenga ā Nuku Aotearoa, the Outdoor Access Commission
- Primary source: https://maps.herengaanuku.govt.nz/maps/rest/services/Herenga_a_Nuku_Cases/MapServer
- Declared outbound hosts: maps.herengaanuku.govt.nz
- Authentication: none
- Last verified: 2026-12-30
- Licence: the Commission's [general CC BY 4.0 statement](https://www.herengaanuku.govt.nz/copyright-and-attribution).
  The service's own licence field is blank. Its
  [metadata](https://maps.herengaanuku.govt.nz/maps/rest/services/Herenga_a_Nuku_Cases/MapServer/info/iteminfo?f=json)
  calls the data "suitable for public consumption".
- robots.txt: the map host answers 501, the main site 404.

| Layer | Kind | Cases on 30 December 2026 | Status |
|---:|---|---:|---|
| 3 | OIO implementation | 133 | 44 active, 89 closed |
| 4 | Road stopping enquiry | 294 | all closed |
| 5 | Tenure review | 64 | all closed |

All 491 were read with none skipped. Each layer is read whole and filtered here, so an odd record is counted.

- The service has other layers (disputes, grants, new access, general enquiries). They are left out: grants name
  applicants, and the rest are not about these three questions.
- `Dataset__Updated` is the same for every record, 3 June 2026. No publishing schedule is given.
- Dates are held as midnight UTC, so the UTC date is the date that was entered.
- Two closed OIO cases (6059 and 6620) have no closing date. Tenure review 62 closes before it opens. Both are
  passed on with a `note`.
- 25 OIO titles carry no readable OIO number.
- Points are rounded to three decimal places, about 100 metres.
