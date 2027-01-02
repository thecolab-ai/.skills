# Source notes

- Primary owner: IUCN SSC Invasive Species Specialist Group (GRIIS) via GBIF
- Primary source: https://cloud.gbif.org/griis/resource?r=griis-new-zealand
- Data licence: CC BY 4.0, stated in the archive's `eml.xml` and on the resource page. DOI 10.48580/d3255
- Declared outbound hosts: cloud.gbif.org, api.gbif.org
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## Requests

1. `https://cloud.gbif.org/griis/archive.do?r=griis-new-zealand`, a 47 KB Darwin Core ZIP, on every run.
2. `https://api.gbif.org/v1/species/search` with `qField=VERNACULAR` against GBIF's own taxonomy, only when a search is not a whole scientific name. Up to three pages of 1000. GBIF asks clients not to send rapid or numerous searches.

## Archive

| File | Used for |
|---|---|
| `taxon.txt` | names, classification, name status, remarks, record year, references |
| `distribution.txt` | establishment, occurrence, pathway, event date |
| `speciesprofile.txt` | `isInvasive`, `habitat` (several joined by a vertical bar) |
| `eml.xml` | release number, publication date, citation |

Tables are tab-delimited, unquoted and joined on `id`. Version 1.13 of 2026-08-26 has 830 records: 443 labelled `invasive`, 370 with the literal text `null` and 17 blank. The last two both become null. Blank pathway and event date are also null.

Records with missing columns, a repeated id or no partner row are left out, counted and named in `meta.skipped`. A missing table or column, an unreadable ZIP or a missing release number gives exit 6.

GBIF's registry has its own, later modification date for this dataset. The skill reports the publication date inside the archive. The publisher schedules major updates at least every two years, with smaller ones between, so the skill warns when a release is over 900 days old.

Common names match a listed species on genus and epithet, ignoring the epithet's Latin ending, because GBIF and GRIIS differ on forms such as *geminata* and *geminatum*.
