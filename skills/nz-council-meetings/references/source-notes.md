# Source notes

- Primary source: https://hastings.infocouncil.biz/ (one of 19 council sites, listed below)
- Authentication: none
- Last verified: 2026-12-22
- Linked in results but never requested: `councillive.ccc.govt.nz` (Christchurch's livestream page) and `aucklandcouncil.resolve.red`

## Councils

| Short name | Council | Host |
|---|---|---|
| `bay-of-plenty` | Bay of Plenty Regional Council | infocouncil.boprc.govt.nz |
| `carterton` | Carterton District Council | carterton.infocouncil.biz |
| `central-otago` | Central Otago District Council | centralotago.infocouncil.biz |
| `christchurch` | Christchurch City Council | christchurch.infocouncil.biz |
| `dunedin` | Dunedin City Council | infocouncil.dunedin.govt.nz |
| `far-north` | Far North District Council | infocouncil.fndc.govt.nz |
| `hastings` | Hastings District Council | hastings.infocouncil.biz |
| `horowhenua` | Horowhenua District Council | horowhenua.infocouncil.biz |
| `hutt-city` | Hutt City Council | huttcity.infocouncil.biz |
| `napier` | Napier City Council | napier.infocouncil.biz |
| `northland` | Northland Regional Council | northland.infocouncil.biz |
| `palmerston-north` | Palmerston North City Council | palmerstonnorth.infocouncil.biz |
| `southland` | Southland District Council | southland.infocouncil.biz |
| `tararua` | Tararua District Council | tararua.infocouncil.biz |
| `taupo` | Taupō District Council | taupo.infocouncil.biz |
| `tauranga` | Tauranga City Council | infocouncil.tauranga.govt.nz |
| `waimate` | Waimate District Council | waimate.infocouncil.biz |
| `wairoa` | Wairoa District Council | wairoa.infocouncil.biz |
| `western-bay-of-plenty` | Western Bay of Plenty District Council | westernbayofplenty.infocouncil.biz |

No public list of InfoCouncil's New Zealand customers was found, so other councils may use it too.
Auckland's old address (`infocouncil.aucklandcouncil.govt.nz`) redirects to `aucklandcouncil.resolve.red`, which this skill does not read.

## Requests

- `GET https://<host>/` returns the current year's meetings on one page of 0.2 to 1 MB. Nothing is split into pages; if that changes, the parser stops with an error.
- An earlier year needs one more request: the page's own year filter form, sent as the View button sends it. The answer must show the year asked for.
- `BusinessPapersAll.aspx` lists every year but leaves out PDF links and meeting times, so it is not used.
- `search` also reads one small contents page for each web agenda: `..._WEB.htm` is a frameset, and `..._BMK.htm` is its list of item titles.
- Requests run one at a time with a short pause. After a 429, no more requests go to that site family; all `*.infocouncil.biz` sites count as one.

## Page formats

- **Table:** 18 councils. Rows are `bpsGridMenuItem`. Column order differs between councils, so cells are read by class name. Dates are `10 Dec 2026` or, in Dunedin, `07/12/2026` (day first).
- **Cards:** Christchurch. Rows are `meeting-row`, with papers grouped under headings.
- **Cancelled and postponed:** free text in the time column (`6pm - CANCELLED`) or the venue line (`MEETING CANCELLED`, `POSTPONED TO TUESDAY 28 APRIL 2026`). "Rescheduled from ..." marks the replacement meeting, so it is not treated as postponed.
- **Item titles:** links whose anchor starts `PDF1_` or `PDF2_ReportName_`. Attachment titles are skipped because they can name submitters.

## Terms

- The `*.infocouncil.biz` robots.txt files hold only an explanation of content signals, with no rule and no signal set. The Bay of Plenty, Dunedin, Far North and Tauranga files allow the home page and `/Open`, and disallow most other paths.
- The listing pages state no copyright licence. Several council websites refused our request for their terms, so per-council reuse terms are unconfirmed.
- Christchurch states that agendas are published at least two clear working days before a meeting, and minutes usually at least two clear working days after.
