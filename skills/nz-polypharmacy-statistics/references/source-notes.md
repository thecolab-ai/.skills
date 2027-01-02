# Source notes

- Primary owner: Health Quality and Safety Commission
- Primary source: https://www.hqsc.govt.nz/our-data/atlas-of-healthcare-variation/polypharmacy-in-people-aged-65-and-over/full-atlas/
- Data licence: HQSC copyright, reproduction with attribution
- Declared outbound hosts: www.hqsc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## How it works

`scripts/cli.py` reads one page. Three tables are found by the caption above them:

| Table | Gives |
|---|---|
| 1 | 5+ medicines, by age group and ethnic group, with numbers of people |
| 2 | every medicine band, by age group |
| 3 | every medicine band, by ethnic group, ages 65 and over |

`findings` returns the paragraphs and bullets under "What the data shows", by heading.

- Medicines count as long-term when the same ones are dispensed in two quarters in a row. The denominator is people
  aged 65 and over enrolled with a primary health organisation. Earlier editions used population projections and a
  quarterly average, so their rates differ.
- The source is claims from community pharmacies for subsidised medicines. Unsubsidised and over-the-counter medicines
  are left out.
- A number of people must be a whole number with comma thousands. `64.533` is not, so it is returned as printed.
- District and trend figures sit in an interactive dashboard, which this skill does not read.

On 30 December 2026 all 44 percentages and 11 of the 12 numbers of people were read. The rates by age match the
sentences on the page (38.1, 70.4 and 47.8 percent).

The fixture is the real page's introduction, data section and dates, with links and pictures removed. It holds national
totals only.
