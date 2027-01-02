# Source notes

The index page links one gzipped CSV whose name carries a release, such as `Transpower_ID_Full_2026.06.v1.csv.gz`
(about 165,000 rows). It has come out once a year, in May or June, for the year that ended the June before. The skill reads
the page on every call and keeps the file for 24 hours under `~/.cache/thecolab-skills/`, with its original
retrieval time.

| Command | Schedule | Content |
|---|---|---|
| asset, list | G5(i) Interconnection Asset Report | eight measures for about 400 pieces of equipment a year |
| national | G4(i) | five measures of the whole grid |
| causes | G4(iii) | system minutes by cause, for underlying, significant and all events |

- In G5(i), `DESCRIPTION` is the equipment code, `SUB_CATEGORY` its class and voltage in kV, `CATEGORY` the measure. Rows
  called `Index Measures for Asset Category` are averages for a class and are left out.
- Classes: CCT circuit, CBL cable, TF transformer, Shunt (CAP capacitor, REA reactor, SVC, SCM, Filter), HVDC.
- Codes changed spelling over the years: `HEN-HEP1` and `HEN-HEP-1`. The skill matches both and shows the published code.
- G5(i) unavailability has the unit `proportion`, but the values are percentages: many are between 1 and 100. Five are
  above 100 (four in 2025, up to 1,360.9; one of 100.01). They are returned with a warning.
- G4(i) unavailability also has the unit `proportion`, and there the values are proportions, although the label says (%).
- Each G4 disclosure restates about five years. The skill takes the newest disclosure for each year; differences are small.
- HAY-SC2 has two figures for planned unavailability in 2019 (0.08 and 2.07). The skill gives neither.
- G4(ii), the connection points, repeats rows with different values and no way to tell them apart. It is not used.
- The data dictionary's introduction speaks of gas businesses; the columns are right for this file.
- "Disclosure year means the 12 month period ending on 30 June of the year the disclosure relates to":
  <https://www.comcom.govt.nz/assets/Uploads/Transpower-Information-Disclosure-Determination-2014-Consolidated-20-May-2026.pdf>.
- Column meanings: <https://www.comcom.govt.nz/assets/regulated-industries/electricity-lines/electricity-transmission/Transpower_ID_Data_Dictionary.json>.

## Access

- Primary source: <https://www.comcom.govt.nz/regulated-industries/electricity-lines/electricity-transmission/information-disclosed-by-transpower/>
- Outbound host: www.comcom.govt.nz
- Authentication: none
- Last verified: 2026-12-30
- Terms: CC BY 4.0 unless otherwise indicated, excluding identified third-party material, logos and imagery (<https://www.comcom.govt.nz/using-our-website/copyright/>). Attribute the Commerce Commission.
- `robots.txt` allows the pages and files used here; it bars only `/admin`, `/dev` and two error pages.
- Requests go through `lib/nzfetch.py`. The site's CDN refuses plain `curl`; a refusal is reported as exit 4, never as an empty answer.
