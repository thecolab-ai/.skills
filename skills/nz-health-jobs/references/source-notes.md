# Source notes

- Primary owner: Health New Zealand | Te Whatu Ora
- Primary source: https://jobs.tewhatuora.govt.nz/jobtools/jncustomsearch.searchResults?in_organid=19739&in_jobDate=All
- Data licence: Unknown. The linked https://careers.tewhatuora.govt.nz/privacy/ returned HTTP 403.
- Declared outbound hosts: jobs.tewhatuora.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public View Jobs page uses the [search feed](https://jobs.tewhatuora.govt.nz/jobtools/jn_search_xml.pr_get_jobad_search_filters?in_organid=19739)
for the count and cards. Read one full feed and check RASP.JOBS[0].total
against its jobs list. Local pages contain up to 25 ads. Keep separate ads
sharing references, verify distinct job links and omit ordering parameters.
Read expertise labels from exp1, exp2 and exp3. Omit multi-value markers
and numeric codes. Individual job pages can show more specific expertise.
Do not use the feed's timestamp to claim a closing hour. Compare the posted
and closing calendar dates to Job details. No update schedule is stated.
The fixture trims the two link formats and multi-area markers with invented
ad content. The jobs host returned 404 for robots.txt.

An intact feed with a matching zero count exits 0. Vacancies remain unknown.
