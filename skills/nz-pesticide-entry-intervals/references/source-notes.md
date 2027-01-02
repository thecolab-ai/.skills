# Source notes

- Primary owner: WorkSafe New Zealand
- Primary source: https://www.worksafe.govt.nz/topic-and-industry/hazardous-substances/regulations/restricted-entry-intervals-for-pesticides/
- Data licence: WorkSafe copyright. "Material may be reproduced free of charge in any format or media without requiring
  specific permission", if accurate, not misleading, and with source and copyright acknowledged. Third-party material is
  excluded. https://www.worksafe.govt.nz/about-us/about-this-site/copyright/
- Declared outbound hosts: www.worksafe.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30
- robots.txt disallows `/search`, `/admin/` and `/security/`. None of those are used.

- Files: the REI page, then the "full list" PDF that it links to (7 pages, July 2025, 109 approvals, 241 interval lines).
- The PDF is read by position: four columns, one row for each HSR number, one line for each dash. The words were compared with a
  second reader (pdftotext) and are the same.
- The page also links current and superseded decision documents. Only current ones are returned, and they are not opened.
- WorkSafe's [quick guide](https://www.worksafe.govt.nz/topic-and-industry/hazardous-substances/regulations/restricted-entry-intervals-for-pesticides/restricted-entry-intervals-for-pesticides-quick-guide/)
  says what must be done during an interval, and that not every pesticide needs one.
- Published oddities that are kept: no unit on two lines (HSR000680, HSR000681), "21days", "Pipfruit11 days", "2 day",
  "blackcurrents".
- Intervals are set under regulation 13.23 of the Health and Safety at Work (Hazardous Substances) Regulations 2017.
- `scripts/pdf_pieces.py` holds the object and font parser of the acvm-register-nz skill, with a smaller page reader.
