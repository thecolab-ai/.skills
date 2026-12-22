# Source notes

- Primary owner: Immigration New Zealand
- Primary source: https://www.immigration.govt.nz/about-us/research-and-statistics/visa-processing-times-by-month/
- Data licence: CC BY 3.0 NZ
- Declared outbound hosts: www.immigration.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-22

## Terms

The site's copyright page (https://www.immigration.govt.nz/about-us/about-this-site/copyright/) licenses its content under Creative Commons Attribution 3.0 New Zealand. Credit the Crown and the Ministry's website. Images, logos and third-party material are excluded.

robots.txt allows the pages used here. It disallows `/_visa-search/`, which serves the fees and decision-times tool, so this skill does not use that tool.

## Pages

- Monthly page: 18 visa types in 4 groups, each with a "last 4 weeks" table and a 6-month table.
- Weekly pages, under `/process-to-apply/waiting-for-a-visa/processing-a-visa-application/how-long-it-takes-to-process-an-application/`: visitor and NZeTA, work, employer and job check, student, resident. Each says "This page is updated weekly".

One command reads one page. The site's bot check (Incapsula) refuses some automated requests. On 22 December 2026 every command worked at first. Within about 15 minutes the site refused this skill from two networks, one of them in New Zealand. The skill reports that as an error (exit code 4) and does not try to get around it.

## Reading rules

- The visa name comes from the section heading. Table captions are inconsistent, and some table numbers are used twice.
- The skill stops with an error if a heading, unit, period or number changes, if a cell is blank, or if the 50%, 80% and 90% figures are out of order.
- The page headings say "Median (50% of applications)", "80% of applications" and "90% of applications", and the text says "number of work days to decide" applications "processed" in the period. The plain wording in `figures` restates that. The definition of working days comes from the weekly pages.
- No publish date appears in the page, its headers or its metadata. Checked 22 December 2026.
