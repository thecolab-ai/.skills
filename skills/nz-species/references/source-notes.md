# Source notes

- Primary owner: Department of Conservation (NZTCS) and GBIF
- Primary source: https://nztcs.org.nz/
- Data licence: NZTCS CC BY 4.0; GBIF licences are per record
- Declared outbound hosts: api.gbif.org,nztcs.org.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-22

## NZTCS: GET requests to two addresses only

NZTCS is an undocumented API behind a public website. **Read and write calls share the same address family, and some GET addresses change data** (for example `updateAssessmentName` and `changeReportPublishedStatus`). The CLI sends GET only, and only to:

- `GET /rest/all-assessments/{speciesId}` - every assessment of one taxon. The reply also contains assessment panel members' email addresses and account details, so the CLI copies a fixed list of fields and drops the rest.
- `GET /rest/reports/reportNames?showArchived=false` - names of the current reports, used to tell whether the copy is out of date.

People can open `https://nztcs.org.nz/assessments/{assessmentId}`, which each result links to.

The site's search works only by POST, so names are looked up in the bundled copy instead. No GET address turns a name into a taxon number.

## The bundled copy

`data/nztcs-current.json.gz` holds the 16,331 current assessments from NZTCS's own Excel export of 22 December 2026 (01:07 UTC). Category totals matched NZTCS's published statistics that day (1,168 Threatened, 3,528 At Risk).

To refresh it when `matches_live_report_list` turns false: open https://nztcs.org.nz/, press the export button, save the file, then run

```bash
python3 skills/nz-species/scripts/build_snapshot.py "NZTCS Exported Data.xlsx" 2026-12-22T01:07:05Z
```

## GBIF

- `GET https://api.gbif.org/v1/occurrence/search` with `country=NZ`, `occurrenceStatus=PRESENT`, `geoDistance`, `year` and facets on `scientificName` and `license`. Facets return at most 1,000 values a page; the CLI reads every page.
- `occurrenceStatus=PRESENT` matters: about 1.4 million recent New Zealand rows record that a species was looked for and not found.
- iNaturalist blurs threatened species (`coordinateUncertaintyInMeters` of about 27,000, "to protect threatened taxon"). Records with an uncertainty of 10 km or more are counted as vague. eBird withholds sensitive species altogether.
- GBIF and NZTCS are joined on scientific name, using NZTCS's current and earlier names. GBIF works mostly at species level, NZTCS often below it.
- The iNaturalist API is not used: its robots.txt disallows it.
