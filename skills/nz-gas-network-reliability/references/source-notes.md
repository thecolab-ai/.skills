# Source notes

The index page links gzipped CSV files whose names carry a release: `GDB_ID_Full_2026.11.v1.csv.gz` (distribution, 212,544
rows) and `GTB_ID_Full_2026.11.v1.csv.gz` (transmission, 60,726 rows). The skill reads the page on every call and
keeps a file for 24 hours under `~/.cache/thecolab-skills/`, with its original retrieval time.

| Command | File | Schedule |
|---|---|---|
| interruptions, outages | GDB | 10a(i) |
| emergencies | GDB | 10b(ii) |
| leaks | GDB | 10b(i) |
| service | GDB | 10b(i) and 10b(ii) |
| transmission | GTB | 10a(i) and 10b |

- Only rows with `NETWORK` = `All` are used for distribution. Powerco also files `Central` and `Lower`, and Vector once filed `Auckland`
  and `North Island`; these repeat the same events.
- The region is in `DESCRIPTION` for outages and in `SUB_CATEGORY` elsewhere. `Region_03`, `0` and `Note: ...` are leftovers of
  the form and are skipped. Spellings that differ only in capitals or punctuation are joined.
- `UNITS` is wrong in places: some counts of emergencies say `hours` and some shares say `No.`. The skill goes by the description.
- 13 rates of third-party damage for 2013 and 2014 are labelled "events/km". Most look like events per 1,000 km, but
  GasNet's 2013 figure (0.059) is per km. They are returned as null.
- Powerco's Hawke's Bay had no emergencies in 2015; the form holds zeros for its times and shares. They are returned as null.
- GasNet's 2013 share within 3 hours (0) is below its share within 1 hour (100 percent). It is returned with a warning.
- Complaints are published per customer and shown per 1,000.
- Definitions are in the determination, schedule 16:
  <https://comcom.govt.nz/__data/assets/pdf_file/0028/59608/Gas-Distribution-Information-Disclosure-Determination-2012-consolidated-in-2015-24-March-2015.PDF>.
  An outage event is an unplanned interruption that affects more than 5 connections (ICPs).

## Access

- Primary source: <https://www.comcom.govt.nz/regulated-industries/gas-pipelines/gas-pipelines-performance-and-data/information-disclosed-by-gas-pipeline-businesses/>
- Outbound host: www.comcom.govt.nz
- Authentication: none
- Last verified: 2026-12-30
- Terms: CC BY 4.0 unless otherwise indicated, excluding identified third-party material, logos and imagery (<https://www.comcom.govt.nz/using-our-website/copyright/>). Attribute the Commerce Commission.
- `robots.txt` allows the pages and files used here; it bars only `/admin`, `/dev` and two error pages.
- Requests go through `lib/nzfetch.py`. The site's CDN refuses plain `curl`; a refusal is reported as exit 4, never as an empty answer.
