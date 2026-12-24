# Source notes

- Primary owner: Federal Court of Australia
- Primary source: https://www.judgments.fedcourt.gov.au/rss/fca-judgments
- Data licence: https://www.fedcourt.gov.au/copyright restricts reuse. See SKILL.md.
- Declared outbound hosts: www.judgments.fedcourt.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [subscription page](https://www.fedcourt.gov.au/subscribe#rssjudgments)
links the RSS 2.0 download. Each item provides a publication time with
offset. The Court's latest judgments HTML instead shows judgment dates.
Read pubDate without converting it to a filing or decision date. The feed
does not state a guaranteed update schedule. Warn if its newest entry is
over 14 days old.

Validate XML, citation, matching link and GUID, court path and unique
citations. A missing description element is unexpected, while an empty
element is a known gap. Search the description locally without including
its text in the result. The feed supplies no independent overall count.
Count only entries in this download. The channel must carry RSS version 2.0,
its title, a Court link and a description before an empty feed is believed.

The fixture keeps observed timestamps, citation numbers and links. Titles
and description text are synthetic. See the [reuse conditions](https://www.fedcourt.gov.au/copyright).
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
