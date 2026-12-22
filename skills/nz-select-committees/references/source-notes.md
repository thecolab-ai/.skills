# Source notes

- Owner: Office of the Clerk / New Zealand Parliament
- Source: `https://selectcommittees.parliament.nz/`, schema at `/swagger/v1/swagger.json`
- Authentication: none
- Last verified: 2026-12-22, from a host outside New Zealand; robots.txt says `Allow: /`
- Reuse terms: unconfirmed; Parliament's copyright page is behind a bot wall

The `www3.parliament.nz` pages this skill used to read are behind a bot wall, so it uses the
select-committee site's own JSON API.

| Endpoint | Returns |
|---|---|
| `POST /api/Data/search` | `{"results": [...], "totalResults": N}`, at most 1,000 rows a page |
| `GET /api/Configuration/currentParliament` | a bare number |
| `GET /api/SelectCommitteeServices/selectcommittees` | current committees |
| `GET /api/SelectCommitteeServices/callforsubmissions/{id}` | one open call |
| `GET /api/Data/{type}/{id}` | one item; `type` is `documentType` with only its letters |
| `GET /api/Data/{id}` | one report |
| `GET /api/Content/filters` | committees by Parliament |

- `documentPreset`: 0 reports, 1 business, 3 open submissions, 4 evidence. Presets 3 and 4 answer
  HTTP 500 unless `column` 0 and `direction` are sent.
- Filters used: `keyword`, `dateFrom`, `parliament` (a string) and `selectCommittee` (an id, not a
  name). The CLI sends an impossible value for each one first and stops if records come back.
- A closing date of `2099-01-01` means none is set. Any date from 2090 on is treated as unset.
- `closingDateNz` is New Zealand wall-clock time with a wrong `Z` suffix in search rows.
- A business row's `publicationDate` is when the feed listed it, often years after the event, so
  `business` leaves `date` empty. Use `item` for the item's own date.
- `memberCommitteeRoles` was empty for the committees checked, so membership is marked unavailable.
- Evidence titles are submitters' names and petition titles contain the petitioner's name. The CLI
  removes both. No account or submission flow is implemented.
