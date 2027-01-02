---
name: nz-audioculture
description: "Search AudioCulture’s New Zealand music history index for artist profiles, articles, labels and collections. Read dated profile aliases, band credits and record labels for personal, non-commercial education. No audio, discography scraping or full articles."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "AudioCulture (Digital Media Trust)"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://audioculture.co.nz/music_index"
  thecolab.allowed_domains: "audioculture.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# AudioCulture music index and artist profiles

For personal, educational, non-commercial use only. Run with Python 3.10+
and no key. Each lookup reads a single public page.

```bash
python3 skills/nz-audioculture/scripts/cli.py search "The Chills" --kind profile --json
python3 skills/nz-audioculture/scripts/cli.py search "Flying Nun" --kind labels
python3 skills/nz-audioculture/scripts/cli.py profile split-enz
python3 skills/nz-audioculture/scripts/cli.py profile the-chills --json
```

- Search indexed names and titles by substring, ignoring case, accents, quotes and dash styles.
  Limit `--kind` to `profile`, `labels`, `articles` or `collections`. Results
  group alternate index names by URL. The index has no update date.
- Pass a profile result's `slug` to `profile`. Preserve the alias label and
  individual member and record label credits. Missing fact boxes are unknown.
  `credit_links` lists member profiles and label pages linked in the credit
  boxes. An unlinked credit may still have its own page.
  Dates describe the published profile and revisions. Do not infer years
  active, current membership or present label affiliation.
- JSON uses `meta` and `results` from `scripts/provenance.py`. Give the
  counts, URL, UTC retrieval time and profile byline with `latest_data`
  (last displayed profile revision or publication date) when present.
  When `partial`, give `skipped_count` and the names or positions in `skipped`.
  The list of alternate names or credits may be incomplete.

[Terms and conditions](https://audioculture.co.nz/terms_and_conditions)
limit use to personal and educational, non-commercial purposes. Written
content in Profiles, Stories, Labels and Scenes is licensed under
[CC BY-NC 3.0 NZ](https://creativecommons.org/licenses/by-nc/3.0/nz/).
Credit AudioCulture and the named writer, link to the source and indicate
the records were reformatted. Images, video and audio are excluded.
See [source notes](references/source-notes.md).
