# Source notes

- Owner/source: New Zealand Parliament Hansard, `https://hansard.parliament.nz/`
- Authentication: none
- Last verified: 2026-12-22, from a host outside New Zealand; robots.txt says `Allow: /`
- Reuse terms: unconfirmed; Parliament's copyright page is behind a bot wall

The pages this skill used to parse are now an empty app shell, so it reads the site's own JSON feed.

| Endpoint | Returns |
|---|---|
| `POST /api/data/search` | `{"value": [...], "@odata.count": N}`, newest first, at most 1,000 rows a page |
| `GET /api/data/searchFilters` | Parliaments, and members by Parliament |
| `GET /api/resources/transcript/YYYY-MM-DD` | the sitting's HTML inside a JSON string, or `null` if the House did not sit |

- Filters that work: `keyword` (double quotes make a phrase), `dateFrom`, `dateTo` (`YYYY-MM-DD` only),
  `parliament`, `types`, `subtypes` and `members` (`[{"id": GUID, "name": "..."}]`). An unknown filter
  name, including `id`, is ignored and returns everything. The CLI first sends an impossible value for
  each filter it uses and stops if records come back.
- `types`: `Daily` (one per sitting), `Debate` (a headed item) and `DebateItem` (one speech, question or
  vote). The full text is searched on `Debate`; the same words can also match a `DebateItem`, so the CLI
  searches debates only to avoid counting twice.
- `progress`: `Final`, `Corrected` or `Draft`.
- Record ids match element ids in the transcript with the dashes removed, which is how `debate` finds
  the text. Older transcripts head oral questions "Questions for Oral Answer".
- Member lists leave out most presiding-officer contributions, which the feed records with an empty member id.
- A bot challenge is reported as `blocked`.
