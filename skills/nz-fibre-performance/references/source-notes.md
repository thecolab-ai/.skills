# Source notes

The index page links gzipped CSV files whose names carry a release, such as
`Fibre_ID_Quality_2026.07.1.csv.gz` and `Fibre_ID_Finance_AM_2026.07.1-csv.gz`. Releases have come about
twice a year. The skill reads the page on every call and keeps a file for 24 hours under
`~/.cache/thecolab-skills/`, with its original retrieval time.

| Command | Schedule | Chorus | Others |
|---|---|---|---|
| connections | Provisioning | 19(i) | 20(i) |
| faults | Faults | 19(ii) | 20(ii) |
| downtime | Availability | 19(iii) | 20(iii) |
| premises | System capacity | 12(i) | 12(i) |

- `CATEGORY1` is the area. The network layer is in `CATEGORY2` for availability and provisioning, and in
  `CATEGORY3` for faults.
- `OBS_MONTH` is the last day of the month observed, or the disclosure date for schedule 12.
- Average downtime carries the unit `minutes per connection` in early years and `minutes` later. It is the same
  measure: across 2,548 records with all three figures, the total minutes divided by average connections gives
  the published average in all but 9 (Chorus, Whanganui, layer 2, 2023).
- Some Enable percentages are typed as text (`100%`). Blanks, `NA` and `-` mean no figure.
- Chorus writes a median of 0 days for months with no connections. The skill returns null there.
- Forecast premises are told apart by their description (`5 Year Forecast|Premises Passed`); the forecast-year column is
  sometimes blank.
- Area names differ between the quality and finance files (`Napier and Hastings`, `Napier & Hastings`).
- Column meanings: <https://www.comcom.govt.nz/assets/file/0030/343389/Fibre_ID_Data_Dictionary.json>.

## Access

- Primary source: <https://www.comcom.govt.nz/regulated-industries/fibre/regulated-fibre-provider-performance-and-data/information-disclosed-by-fibre-providers/>
- Outbound host: www.comcom.govt.nz
- Authentication: none
- Last verified: 2026-12-30
- Terms: CC BY 4.0 unless otherwise indicated, excluding identified third-party material, logos and imagery (<https://www.comcom.govt.nz/using-our-website/copyright/>). Attribute the Commerce Commission.
- `robots.txt` allows the pages and files used here; it bars only `/admin`, `/dev` and two error pages.
- Requests go through `lib/nzfetch.py`. The site's CDN refuses plain `curl`; a refusal is reported as exit 4, never as an empty answer.
