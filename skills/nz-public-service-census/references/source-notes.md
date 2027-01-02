# Source notes

- Primary owner: Public Service Commission Te Kawa Mataaho
- Primary source: https://www.publicservice.govt.nz/data/public-service-census
- Data licence: CC BY 4.0 (https://www.publicservice.govt.nz/terms-and-conditions-copyright)
- Declared outbound hosts: www.publicservice.govt.nz
- Access mode: public-download (a page, then the CSV it links to)
- Authentication: none
- Last verified: 2026-12-30

## Files

Eleven pages under the census section link to 42 CSV files. The skill reads the 39 survey files. It leaves out workplace
health measures, health measures by occupation and workplace injuries, which are payroll and ACC data, not survey answers.
File folders vary, so links are read from the page each time. There is no `robots.txt` (404).

Column layouts differ. `scripts/census.py` names the columns for each topic, and a file that loses one is an error. Fixed
question text is used where a file does not repeat the question.

## Oddities in the files

- **Zeros.** In "Bullying or harassment – reporting" every agency's answers should add to 1. At small agencies they add to
  0, so a zero may indicate suppression. The same agencies show 0 in the other bullying and unfair treatment files. A 0 is kept only
  where the answers to its question add to 1 without help, as in workload, stress, qualifications and AI use. Other zeros
  are returned as null. The Commission's pages do not explain this.
- The grouping file has no survey year. Its 2025 label comes from the accompanying census page. An explicit SurveyDate takes precedence.
- Blanks appear in Intention and Languages. They are null too.
- Six files print "M?ori" and "K?kiri". The macrons are put back.
- One row is repeated in the reporting file. It is returned once.
- The GCSB and NZSIS are missing from eight files, including pay, reporting and reasons for leaving.
- Two agency names appear only in 2021 rows: Te Kāhui Whakamana Rua Tekau mā Iwa-Pike River Recovery Agency and the
  Independent Monitor of the Oranga Tamariki System.

## Checked on 30 December 2026

- All 39 files read: 10,696 results, none skipped.
- Whole Public Service: 12.1% bullied or harassed, 9.2% bullied, 14.4% treated unfairly, 23% well above capacity, 54% with
  no plans to leave. All match the Commission's pages.
- Treasury: well above capacity 0.204793; often stressed 0.358314.

## Tests

CSV fixtures are header plus chosen rows of the live files, in their own encodings. `links.html` holds the download links.
