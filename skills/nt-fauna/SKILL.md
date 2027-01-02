---
name: nt-fauna
description: "Search Australia's Northern Territory fauna checklist by common or scientific name, animal group or Territory classification. Returns NT and Commonwealth conservation codes and introduced status as published. No sightings, species identification or legal advice."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Northern Territory Government"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.nt.gov.au/dataset/nt-fauna-species-checklist"
  thecolab.allowed_domains: "data.nt.gov.au, ftp-dlrm.nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory fauna checklist

Search the [NT Government checklist](https://data.nt.gov.au/dataset/nt-fauna-species-checklist) with Python 3.10+ and network access.

```bash
python3 scripts/cli.py --name "Gouldian Finch"
python3 scripts/cli.py --group reptiles --code CR --json
python3 scripts/cli.py --name "Lates calcarifer" --json
python3 scripts/cli.py --group fish --page 2 --json
```

- Combine case-insensitive filters. Name matches a substring of common name, species or subspecies. Groups are frogs, birds, mammals, reptiles, fish and invertebrates. Only threatened invertebrates are covered.
- `--code` matches the entire Territory Parks and Wildlife Act classification, including suffixes. For example, EN and EN-EXNT differ. Read `territory_description` for the explanation from the workbook CLASSIFICATION sheet. It applies only to the Territory code. Keep the Environment Protection and Biodiversity Conservation Act (EPBC) code separate. Quote the codes and introduced status as printed. A blank field means unknown.
- With no filters, browse all records. Each page contains up to 50 taxa in workbook order. Follow `meta.next_page` until null. Only `complete` means the current response contains all matches. Counts include subspecies.
- Cite the update date and UTC retrieval time. These records include historical classifications and extinct taxa. Presence on the list does not establish a current sighting, local distribution or legal protection.

Credit the Northern Territory Government, NT Fauna Species Checklist, [Creative Commons Attribution](http://www.opendefinition.org/licenses/cc-by) as linked by the portal. The CLI extracts and filters workbook cells. See [source notes](references/source-notes.md) for parsing and error handling.

The data.nt.gov.au robots.txt excludes /api/ and asks for ten seconds between requests to the portal.

Check the notice, `meta.skipped_count` and `meta.skipped` for empty groups and skipped rows. Verified matches from readable groups remain available with `complete` false. If the classification key cannot be read, use the published codes and leave the descriptions unknown. A search with no matches on an incomplete checklist exits 6 on any page.
