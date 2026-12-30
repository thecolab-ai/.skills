# Source notes

- Primary owner: Ministry of Business, Innovation and Employment
- Primary source: https://www.building.govt.nz/building-code-compliance
- Data licence: Crown copyright, CC BY 4.0 unless indicated (https://www.building.govt.nz/about-building-performance/copyright)
- Declared outbound hosts: www.building.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

A GET of the index supplies codes, summaries and links. Check the number of cards, known codes and uniqueness before filtering.
Flag an unreadable number or link and exclude that card. Never infer a URL.
Filtered totals count only matching cards, including matches with missing links.
The index issues list still covers the entire index. Keep each verified
code and URL if its descriptive fields are missing. Record the affected
clauses and fields separately from any skipped documents. The two specific-building
cards have icons in place of numbers. A second GET for documents follows the
selected clause, checks its heading, and reads only the Current version column.
Main PDF cards must have distinct links, titles and parseable effective dates
no later than today in NZ. Keep older dates because documents have different
amendment histories. The pages show no reliable update cadence or page date.
Replacement pages are nested links under the relevant amendment. Require
a unique link and replacement title. Keep their separate effective date
unknown and exclude them from the main count. PDF sizes come from the labels. Availability is unchecked.
Return the published Read clause link when its code and legislation host
match. The skill does not fetch this link. For A1–A3 require the matching
general provision referral in the absence of the PDF section. The fixture
includes trimmed A1 and H1 links.

Skip an unreadable document and its replacements together. Identify each
skip by position and title when available. Count these groups in total.
Fail if the section boundaries are unclear or no verified documents remain.

Exit 2 covers unknown clauses and unmatched searches, 4 blocked or rate
limited, 5 transport failures, and 6 changed or absent sections and incomplete
pages. The source lists no independent PDF total, so a whole missing card
cannot be detected if the remaining markup is intact.

The fixture trims MBIE's index to F9 and H1 and H1 to two PDFs. It also
retains the two E3 cards and their nested link, normalising whitespace. Source text © Crown, MBIE, CC BY 4.0.
