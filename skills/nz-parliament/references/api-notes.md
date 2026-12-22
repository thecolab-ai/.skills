# nz-parliament — API & source notes

Data sources: **bills.**, **questions.** and **petitions.parliament.nz**, each a Blazor
front-end backed by a public same-origin JSON API, plus the current Parliament number from
**selectcommittees.parliament.nz**. Keyless, read-only; no login, account, or browser needed.

## Bills endpoints

### Search / list bills — `POST /api/data/search`
JSON request body (send the full shape — omitting fields makes the API return
HTTP 500). Key fields:

| field | value |
|-------|-------|
| `documentPreset` | `1` (bills; this endpoint only serves bills — other presets 500) |
| `keyword` | full-text search string, or `null` |
| `billTab` | `"Current"` (default) or `"All"`. "Current" keeps bills from earlier Parliaments |
| `column` / `direction` | sort; `17` / `1` = the site default (latest activity) |
| `pageSize` / `page` | paging (CLI caps `pageSize` at 50) |
| `status`, `documentTypes`, `documentSubtypes`, `billStages`, `terminatedReasons` | arrays, send `[]` |
| (many other fields) | send `null` — see `_search_payload` in `cli.py` |

Response: `{ "results": [...], "pageSize", "page", "totalResults" }`. Each result
is **camelCase**: `id`, `title`, `billNumber`, `itemType` (Government / Member's /
Local / Private), `status`, `billCurrentStageName`, `parliamentNumber`,
`lastStageDate`, etc. Note: the **sponsoring MP is not in search results**
(`memberName` is null even for Member's bills) — it only appears in the detail.

### Bill detail — `GET /api/data/Bill/{id}`
`{id}` is the GUID from a search result. Response is **PascalCase**: `Title`,
`BillNumber`, `BillTypeName`, `BillStatusName`, `BillCurrentStageName`,
`ParliamentNumber`, `Description`, `IntroducedDate`, `FirstReadingDate`,
`BillLegislationUrl`, `Stages` (`[{Name, Date}]`), `Attachments`, and `Members`
(`[{PreferredFormOfAddress, DisplayName, SortedName, ...}]` — no party field).

### Facets — `POST /api/data/Facet`
Same body as search; returns available filter values (`parliaments`,
`committees`, `documentStages`, etc). Not used by the CLI but handy for discovery.

## Current Parliament

`GET https://selectcommittees.parliament.nz/api/configuration/currentParliament` returns a bare
number (55 on 22 December 2026). On that date the bills "Current" tab held 92 bills, none from the
55th Parliament (85 from the 54th, 6 from the 53rd, 1 from the 51st). A bill reinstated in a later
Parliament keeps its original number, so an old number does not prove a bill has lapsed, and the
feed has no reinstatement field.

## Written questions: `POST https://questions.parliament.nz/api/data/search`

Response: `{"value": [...], "@odata.count": N, "page", "pageSize"}`; 683,552 records from 2003 on.
The question and reply text are in the search result. `GET /api/data/searchFilters` lists members
and ministers by Parliament.

- Filters that work: `keyword`, `dateFrom`, `dateTo` (`YYYY-MM-DD` only), `parliament` (number),
  `members` and `ministers` (`[{"id": GUID, "name": "..."}]`; only the id matters).
- Filters that are ignored and return everything: `questionNumber`, `questionYear`, `portfolio`,
  `portfolios`, `roles`, `ministerName`, `statusId`. For one question, search the phrase
  `"41385 (2026)"` and match number and year exactly.
- `statusId` 3 is a withdrawn question.

## Petitions: `POST https://petitions.parliament.nz/api/petition/search`, `GET /api/petition/{id}`

Response: `{"results": [...], "totalResults": N}`; 4,904 records from the 44th Parliament on.

- Filters that work: `keyword`, `status` (exact label), `parliament` (a **string**; a number is a 400).
- `column: 3, direction: 1` sorts by signatures; `column: 2` by date.
- The `status` filter treats a petition past its closing date as "Closed For Signatures", while the
  row still says "Open" (277 rows on 22 December 2026).
- Every title is `Petition of NAME: SUBJECT`. The CLI removes the name, omits the petitioner's
  reasons, report titles and presenting member, and drops keyword hits that match only the name.

## Shared traps

- An unknown filter name is ignored without an error. `verify_filters` sends an impossible value
  for each filter used and stops if anything comes back.
- `lastModified` is New Zealand wall-clock time with a wrong `Z` suffix; the CLI emits the offset.
- robots.txt on these hosts says `Allow: /`.

## Resolution

`bill <ref>`: if `<ref>` is a GUID it is fetched directly; otherwise it is treated
as a bill number (e.g. `324-1`), searched across all bills, and matched on exact
`billNumber` (falling back to the top hit).

## Bill page URLs

Human pages are `https://bills.parliament.nz/v/6/{id}` (the `/v/6/` view prefix is
stable on the current site). Search results carry no URL, so the CLI constructs it.

Questions are at `https://questions.parliament.nz/written-questions/question/{id}` and petitions
at `https://petitions.parliament.nz/{id}`, the routes in each site's own code.

## Scope / limitations

MP directory data and other pages on `www.parliament.nz` sit behind a bot wall and are out of
scope. Votes, Hansard and select committees have their own skills.

## CI / smoke tests

`smoke_test.py` exercises `bills`, `bill`, `questions` and `petitions`. All are
keyless. Network / upstream 5xx errors are treated as SKIP, not failures.
