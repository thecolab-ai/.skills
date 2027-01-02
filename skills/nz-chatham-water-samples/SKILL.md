---
name: nz-chatham-water-samples
description: "Look up water quality test results for the Chatham Islands: newest and past samples since 2005 from streams, lakes and Te Whanga Lagoon, including Lake Rangitai, Lake Huro, Awamata Stream, Nairn River and Te Awainanga River. Covers E. coli, enterococci, nitrogen, phosphorus, clarity, pH, salinity, oxygen and temperature, with sample date and detection limits. No swimming or drinking advice, live sensor readings, tap water, or mainland sites."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "chatham-islands"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Environment Canterbury"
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
  thecolab.source_url: "https://www.ecan.govt.nz/data/water-quality-data/"
  thecolab.allowed_domains: "www.cic.govt.nz,www.ecan.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Chatham Islands water samples

```bash
python3 scripts/cli.py latest "Lake Rangitai" --json
python3 scripts/cli.py latest "Te Whanga" --measure "E. coli"
python3 scripts/cli.py latest SQ34829
python3 scripts/cli.py history "Awamata" --measure "Total Nitrogen" --from 2024-01-01 --json
python3 scripts/cli.py history "Lake Huro" --measure pH
python3 scripts/cli.py sites
```

The site list is Chatham Islands Council's own: 14 streams and eight lake or lagoon sites. The
results come from Environment Canterbury's file for each site and go back to 2005.

- `latest` gives the newest result of each measurement taken in the last year of sampling. Older
  ones are named in `not_measured_in_last_year`. Add `--measure` to see one of them.
- `history` needs `--measure` and gives three years unless `--from` and `--to` say otherwise.
- `value` is exactly as printed. With `qualifier` `<` or `>` the result is only a limit, and
  `number` is `null`. Say "less than 10", never 10 or zero.
- Units differ between measurements, and between similar ones. pH has none (`unit: null`).
- Te Whanga Lagoon has three sites. A name that fits up to four sites returns them all.
- Samples are taken about four times a year and can take three months to appear. An `OLD` warning
  means the newest is over 200 days old. Always give the sample date.
- `sample_time` is as printed, without a stated time zone. `null` means no time was given.
- `partial: true` names the lines that could not be read.

Environment Canterbury calls this provisional information that it has not yet checked, and
says to consider that before using it for personal or public safety. A result from months ago
does not say if water is safe to swim in or drink today.

For river and beach grades elsewhere use `lawa-nz`. For groundwater use `canterbury-groundwater`.
See [source notes](references/source-notes.md).

## Reuse

CC BY 4.0 under the [water quality data terms](https://www.ecan.govt.nz/document/download?uri=3957205).
They ask for this credit: "This work uses material sourced from [title of work], which is licensed under
a Creative Commons Attribution 4.0 International licence by Environment Canterbury." Pass on the link to
the terms with the data.
