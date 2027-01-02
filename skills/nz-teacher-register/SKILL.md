---
name: nz-teacher-register
description: "Check the New Zealand Teaching Council public register by surname, full name or registration number. Returns the displayed certification category, expiry and notes for teachers or Limited Authority to Teach (LAT) holders. No identity or eligibility decision."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Teaching Council of Aotearoa New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://teachingcouncil.nz/en/find-a-registered-teacher"
  thecolab.allowed_domains: "teachingcouncil.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Teaching Council public register

Check a [New Zealand teacher or Limited Authority to Teach holder](https://teachingcouncil.nz/en/find-a-registered-teacher) from the repository root.

```bash
python3 skills/nz-teacher-register/scripts/cli.py --surname Feather --page 2 --json
python3 skills/nz-teacher-register/scripts/cli.py --surname "Feather, J" --json
python3 skills/nz-teacher-register/scripts/cli.py --lat --surname Brook
```

- Use `--number` with the registration number in place of the surname and page for one specific record. Preserve leading zeros. Otherwise use at least two letters of the surname. Add `--lat` to search LAT holders separately.
- To narrow a search use `--surname "Surname, First"` or a first initial after the comma. Preserve macrons, as the Council distinguishes spellings. If a hyphenated surname returns zero, the CLI tries spaces once. Report which spelling returned the matches.
- Report the search type, page and result count. One local page holds up to 20 results. Use `meta.next_page` for subsequent pages. Report partial results and skipped positions with numbers when available in `meta.skipped_records`. Matches can be historical, and names can coincide. A missing match leaves registration unknown.
- Keep the council's certification category and annotations with the expiry. The date flag compares the listed expiry with the New Zealand calendar day. A blank or null expiry means unknown, including on Cancelled entries. Null annotations mean no notes shown. A date alone cannot establish practising status. Never infer identity, eligibility to teach or suitability for employment.
- Include the source URL and UTC retrieval time. The council provides no overall register update timestamp. See [source notes](references/source-notes.md).

The [Teaching Council privacy policy](https://teachingcouncil.nz/en/privacy-policy) covers collection, storage, use and sharing of personal information. No open licence for register data was identified. Use for individual checks, keep queries private and avoid redistributing personal data.

An empty register response on page 1 succeeds (exit 0). Registration status remains unknown.
