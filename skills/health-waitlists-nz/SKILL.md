---
name: health-waitlists-nz
description: "Count how many people are waiting for a hospital specialist appointment or planned surgery in New Zealand, by district, region, specialty, month and (for elective care) ethnicity, and how many are over or under 120 days. Use for hospital waiting lists, surgery backlogs, first specialist assessment (FSA) and elective queues. Not for one person's expected wait, emergency department waits, GP waits or booking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Health New Zealand | Te Whatu Ora"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://static.info.content.health.nz/docs/publications/waitlist-detail-extract-q1-2026-27.xlsx"
  thecolab.allowed_domains: "static.info.content.health.nz,www.healthnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hospital waitlists

Reads Health NZ's quarterly waitlist detail extract with `scripts/cli.py`.

```bash
python3 scripts/cli.py summary
python3 scripts/cli.py waits --type fsa --district canterbury
python3 scripts/cli.py waits --type fsa --specialty cardiology --by district
python3 scripts/cli.py trend --type elective --district canterbury --specialty orthopaedic --months 13
python3 scripts/cli.py latest --json
```

There are two separate lists. Always say which one a figure is from:

| `--type` | Who is counted |
|---|---|
| `fsa` | People waiting for a first specialist assessment |
| `elective` | People waiting for elective (planned) treatment, such as surgery. Only this list has `--ethnicity` |

- `waits` gives one month (`--month YYYY-MM`, newest by default). `--by region|district|specialty|ethnicity` splits it, longest queue first.
- `trend` gives one row a month (`--from`, `--to` or `--months`).
- `latest` lists specialties, districts grouped by region and the elective ethnicity labels from each extract. If you give both a district and a region they must go together. Districts are the old DHB areas, so Wellington city is `Capital and Coast`. The two lists name some specialties differently.
- Every command takes `--json`.

## Reading the answer

- Figures are **counts of people in the queue on the last day of a month**, split at **120 days**. They are not waiting times. Never turn them into one person's expected wait.
- `percent_under_120_days` is a share of people waiting, worked out from the two published counts. It is not Health NZ's official target result, and the file says its figures may differ from official ones.
- `<5` means Health NZ hid a count of 1 to 4, and applies only to the count it sits in. Any plain number, even `0` or `3`, is the published count or worked out only from published counts. A total over hidden counts is `null` with `total_waiting_range`; don't fill the gap.
- `RANKING UNCERTAIN` names queues that could be longer than one listed above them, because the source hid small counts. Don't call a row the longest queue without saying so.
- `null` with "no row in the source" is not a zero.
- `districts_without_row` lists districts the source has no row for, so the total leaves them out. Name them with the figure, and don't call it the full regional or national total.
- Repeat any `STALE`, `PARTIAL` or `RANKING UNCERTAIN` warning with the figure.
- This is not medical advice. If someone's condition gets worse they should contact their GP or Healthline (0800 611 116), or call 111 in an emergency.

## Source and terms

One run downloads one 6 MB file, plus a refused request for each newer quarter name that isn't published yet (at most four requests). Allow 10 to 20 seconds.
Licence: CC BY 4.0, credit Health New Zealand ([copyright page](https://www.healthnz.govt.nz/copyright)).
The robots.txt on www.healthnz.govt.nz disallows automated access except by named search engines; this skill does not request that site. The file host's own robots.txt could not be read (HTTP 403). Check that your use is allowed.

`references/source-notes.md` covers file naming, source faults, error codes and small counts. Run `scripts/test_contract.py` for the offline checks and `scripts/smoke_test.py` for a live one.
