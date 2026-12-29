# Source notes

- Primary owner: High Court of Australia
- Primary source: https://www.hcourt.gov.au/cases-and-judgments/judgments/judgments-1998-current
- Data licence: Commercial and non-commercial reproduction under https://www.hcourt.gov.au/terms-use
- Declared outbound hosts: www.hcourt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public Drupal form takes keywords or case_number, a page size of 100
and a zero-based page offset. Confirm the echoed filters, displayed range,
next link and card count. Unmatched keyword and case searches on 26 December 2026 omitted the
summary. The trimmed empty fixtures retain the echoed inputs, selected page
size, both empty facets and blank judgment view. Require all these signals
when the summary is absent. A filtered first page with an explicit
0–0 of 0 summary also qualifies if no cards, paging or service errors
contradict it. The separate year facet returned
HTTP 403 during verification. The CLI uses the working listing form.

The Court publishes judgments on delivery. The index can omit dates,
including the entry for [1999] HCA 27. Preserve combined case numbers
and titles on a single record. An empty citation field can occur on one
entry even when a different judgment for the same case has a citation.
Keep it null. Do not construct dates from filing years. The Before field
can be empty, plain text or nested markup. Keep the Court's abbreviations.
Skip malformed cards and both sides of duplicate links or known citations.
The source range and total include skipped cards. Fail if no card is usable
on a non-empty page. Keywords are sent with original spelling and punctuation
so the echoed search can be checked. The Court matched O’Connell and
Ābdel–Hady, but a lone dash returned the entire index.

The fixture is an unofficial trimmed copy from the High Court of Australia
[case-number results](https://www.hcourt.gov.au/cases-and-judgments/judgments/judgments-1998-current?case_number=M105%2F2025&items_per_page=100)
for [2026] HCA 42, retaining the corporate title and date and omitting
the bench. See the [terms](https://www.hcourt.gov.au/terms-use).
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
