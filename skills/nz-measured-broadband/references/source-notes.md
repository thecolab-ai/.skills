# Source notes

The index page lists PDF reports. Numbered ones ("Report 29 – October 2026") are used; older seasonal reports and the 2021 CSV files are not.

- The PDFs are 5 to 70 MB, mostly charts. `scripts/cli.py` asks for 256 KB parts with HTTP `Range` requests and fetches only those
  that hold the opening page and the tables at the back, usually 2 to 4 MB. Parts are kept for 24 hours under `~/.cache/thecolab-skills/`.
- `scripts/pdftext.py` reads the PDF with the standard library: cross-reference tables and streams, Flate, font maps, text positions and ruled lines.
- `scripts/tables.py` finds the tables by title, because their numbers and pages differ between reports. Plan and provider names span
  several rows, so each is matched to its rows by the cell borders. If a name does not stand beside the middle of its rows, the row is left out
  and named in a warning.

| Command | Table title |
|---|---|
| plans | Download, Upload and Latency Performance by Plan |
| providers | Fibre 500 and Fibre Max Download, Upload and Latency Summary by RSP |
| video | Latency to Various Video Conferencing Services by RSP, Fibre Plans Only |

- RSP means retail service provider. SFA means specified fibre area.
- Reports 19 to 23 test free and paid versions of video services apart; the version is added to the service name.
- Reports 19 to 21 leave the upload speed of Fibre 50 blank. It is null here, with a warning.
- On 2026-12-30 all three tables of reports 19 to 29 were read without a skipped row. The 40 speed rows each of reports 27 and 28 matched a separate PDF tool.
- The test files are pages of reports 29 and 24 without pictures and embedded fonts.

## Access

- Primary source: <https://www.comcom.govt.nz/regulated-industries/telecommunications/monitoring-the-telecommunications-market/monitoring-new-zealands-broadband/reports-from-measuring-broadband-new-zealand/>
- Outbound host: www.comcom.govt.nz
- Authentication: none
- Last verified: 2026-12-30
- Terms: CC BY 4.0 unless otherwise indicated, excluding identified third-party material, logos and imagery (<https://www.comcom.govt.nz/using-our-website/copyright/>). Attribute the Commerce Commission.
- `robots.txt` allows the pages and files used here; it bars only `/admin`, `/dev` and two error pages.
- Requests go through `lib/nzfetch.py`. The site's CDN refuses plain `curl`; a refusal is reported as exit 4, never as an empty answer.
