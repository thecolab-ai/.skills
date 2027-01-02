# Source notes

- Primary owner: Ministry of Business, Innovation and Employment (MBIE); survey delivered by Ipsos
- Primary source: https://teic.mbie.govt.nz/teiccategories/datareleases/tss/
- Data licence: CC BY 4.0, stated in the `license` field of every file
- Declared outbound hosts: teic.mbie.govt.nz
- Access mode: public-download (JSON files behind the page's charts)
- Authentication: none
- Last verified: 2026-12-30 (published 22 December 2026, winter 2026 wave)

## Files

All are under `https://teic.mbie.govt.nz/teiccategories/datareleases/data/tss/` and hold a description followed by the data.

| File | Shape | Command |
|---|---|---|
| `regional_benefits.json` | wave > visitor type > rows per region | `benefits` |
| `tourism_benefits.json` | wave > region > rows per visitor type | `benefits --to new-zealand` |
| `tourism_impact.json` | wave > visitor type > topic > rows per region | `impacts` |
| `tourism_engagement.json` | wave > region > question > rows per answer | `engagement` |

## Question wording

- `impacts`, `engagement` and `benefits --to region` use the wording printed on the source page (questions 6 and 13 and the four
  engagement questions).
- `benefits --to new-zealand` is question 2. The page prints it as "How much do you agree or disagree with the following
  statements about tourism (International/Domestic/Total) in New Zealand?" under the heading "New Zealand benefits from
  tourism", so the CLI joins the two.

## Traps

- "Overall" is the source's `Total`: a separate answer about all tourism, not a sum of domestic and international.
- When nobody in a region answered "Don't know" to an engagement question, the source has no row for it, and neither does the CLI.
- The source spells the region "Hawkes Bay".
- Answers are rounded and may add to 99.8 to 100.2.
- MBIE publishes credibility intervals and sample details as separate PDFs on its own site, which our network could not open.
- The data site has no robots.txt (HTTP 404).
