# Source notes

- Primary owner: Health Quality and Safety Commission
- Primary source: https://www.hqsc.govt.nz/resources/resource-library/202425-health-and-disability-sector-harm-adverse-events/
- Data licence: HQSC copyright, reproduction with attribution
- Declared outbound hosts: www.hqsc.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## How it works

`scripts/cli.py` reads the resource library's list of harm events infographics, opens the newest year and reads the
Word file on that page with `scripts/word.py`. If the newest year has only a PDF, the year before is read and
`edition_warning` says so. The 2023/24 summary is PDF only.

## The Word file and the PDF disagree

The PDF is the designed infographic. The Word file is an accessible copy whose own footer says "Source converted from
uploaded infographic". On 30 December 2026, for 2024/25:

| Service | Type | Word file | PDF |
|---|---|---|---|
| Aged residential care | Behaviour | 26 | 45 |
| Aged residential care | Consumer accidents | 45 | 26 |
| Aged residential care | Other | 7 | 18 |
| Aged residential care | Adverse outcome | 18 | 7 |
| Aged residential care | Health care associated infection | missing | 6 |
| Health New Zealand | Behaviour | missing | 235 |
| Health New Zealand | Medication/IV fluids | 235 | 27 |
| Health New Zealand | Medical device/equipment | 27 | 6 |

The PDF's types add up to the stated 2,004 and 1,071. The Word file's add up to 1,998 and 1,065. The Commission's own
[aged residential care analysis](https://www.hqsc.govt.nz/resources/resource-library/arc-analysis-adverse-events-20242025/)
gives 45 behaviour events, as the PDF does. So the PDF is very likely right, but the skill still shows both.

The PDF's numbers are held in `cli.py` and used only while the page links to that same PDF (its address carries a
hash). They confirm or dispute a number and never replace one. For any other PDF, `compared_with_pdf` is false and a
table that does not add up to its stated total is marked partial.

**To update for a new year:** read the new PDF by eye, replace the `PDF` table in `cli.py`, and change this section.

All nine service totals and both ethnicity rows agree in the two files.

Fixtures are the text of the 2024/25 Word file without formatting, and trimmed copies of the pages. They hold national
totals only.
