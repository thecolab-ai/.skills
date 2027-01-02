---
name: nz-doc-podcast
description: "Search New Zealand Department of Conservation Sounds of Science podcast episodes by topic, species, guest name or episode number. Return publication dates, durations and links to audio and published transcripts. Excludes speech search and playback."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Department of Conservation"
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
  thecolab.source_url: "https://feeds.blubrry.com/feeds/doc_sounds_of_science.xml"
  thecolab.allowed_domains: "feeds.blubrry.com,media.blubrry.com,transcripts.blubrry.com,podcastindex.org,www.itunes.com,www.doc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# DOC Sounds of Science

Run in the skill folder. Each lookup reads the full
[RSS feed](https://feeds.blubrry.com/feeds/doc_sounds_of_science.xml)
linked from [DOC’s podcast page](https://www.doc.govt.nz/news/podcast/).

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --query kakapo --json
python3 scripts/cli.py --episode 1
```

Search checks literal substrings in titles and descriptions, ignoring case,
extra whitespace and macrons. `matched_fields` identifies where the text
appears. A name in show notes can be a passing mention. There is no search
inside the recording or transcript. Use either a phrase or a number.

- Report the newest item date (`meta.latest_data`) and UTC retrieval time.
  This is a historical feed with irregular releases. No guarantee of recent
  episodes. Dates use Pacific/Auckland with offsets. Durations are h:mm:ss.
- `feed_total` counts all RSS items including the unnumbered trailer.
  `paging_complete` refers only to the current feed. Use `returned` for matches.
- Audio links and optional transcript links are supplied by the feed.
  An empty transcript list means none linked there. The skill does not
  download or check media, captions or playback availability.
- Exit 2 means invalid input or no match. Codes 4, 5 and 6 indicate blocked,
  unavailable or invalid data.

Credit the Department of Conservation. The RSS licence field states copyright
in the DOC Sounds of Science Podcast. No general reuse permission for these
recordings is assumed. The [DOC website terms](https://www.doc.govt.nz/footer-links/copyright/)
apply CC BY 4.0 to covered Crown material and exclude separately licensed
and third-party material.

See [source notes](references/source-notes.md) for RSS checks.
`scripts/provenance.py` supplies JSON envelopes. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for one live query.
