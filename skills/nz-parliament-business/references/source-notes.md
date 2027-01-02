# Source notes

- Primary owner: New Zealand Parliament
- Primary source: https://www.parliament.nz/en/pb/order-paper-questions/
- Data licence: CC BY 4.0, https://www.parliament.nz/Copyright
- Declared outbound hosts: www.parliament.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

robots.txt allows all paths. The three HTML archives are read instead of the Atom feeds because a feed
stops at 20 entries, cuts statements short and leaves progress records blank. On 2026-12-30 they held 925
Order Papers and 389 statements (20 a page) and 835 progress records (10 a page), newest first. They
start in December 2014, 2010 and February 2016 respectively. A date is found by halving the page range, at most seven requests.

Order Papers are PDFs. `scripts/pdf_text.py` is the reader from `acvm-register-nz`, copied unchanged, and
`scripts/order_paper.py` places each word in a column using the printed heading (Name of bill, Stage of
consideration, Bill no, Times for debate). A line gap wider than normal starts a new paragraph: title,
then person in charge beside the stage, then details. Eleven papers from April 2015 to September 2026 were
parsed: every numbered list ran from 1 without a gap and no line was skipped.

The date inside the PDF must equal the listed date. Order Papers can be replaced by a final version on the
sitting day. When both are listed the final one is used and `other_versions` links the rest.

The 54th Parliament's last sitting was on 23 September 2026. The 55th had published nothing by the date
above, so "today" was tested as an empty answer.

Exit codes: 2 bad input, 4 blocked, 5 unavailable, 6 changed layout or a listing that cannot be trusted.
