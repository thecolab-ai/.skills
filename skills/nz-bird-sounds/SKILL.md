---
name: nz-bird-sounds
description: "Find New Zealand bird songs, calls and dawn chorus recordings from DOC by English or Māori name. Returns MP3 links, duration labels and recording notes. No audio identification or playback."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Department of Conservation (NZ)"
  thecolab.source_type: "official"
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
  thecolab.source_url: "https://www.doc.govt.nz/nature/native-animals/birds/bird-songs-and-calls/"
  thecolab.allowed_domains: "www.doc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bird songs and calls from DOC

Use Python 3.10+ from the repository root. Read the one public index page
without a key. The command returns links and does not download the audio.

```bash
python3 skills/nz-bird-sounds/scripts/cli.py --json
python3 skills/nz-bird-sounds/scripts/cli.py --query kaka --json
python3 skills/nz-bird-sounds/scripts/cli.py --query "dawn chorus"
```

Search adjacent whole words in titles, ignoring case, punctuation and
macrons. For example, `kaka` matches kākā and excludes kākāpō. Only names
in DOC's titles work. A miss says nothing about other recordings or which
birds are present in an area. Titles may repeat for different recordings.

Quote the title, notes and MP3 link. Keep `duration_label` as printed
(minutes and seconds unless a warning flags ambiguous formatting).
Return `meta` and `results` from `scripts/provenance.py`, including the
matched and page totals, source URL and UTC retrieval time. Recording and
update dates are unknown. See [source notes](references/source-notes.md).

[DOC's copyright terms](https://www.doc.govt.nz/footer-links/copyright/)
permit commercial reuse of the bird songs under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the Department of Conservation (NZ), link to the source and licence
and identify any changes. The index text is reformatted here.
