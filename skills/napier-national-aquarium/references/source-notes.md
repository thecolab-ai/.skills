# Source notes

- Primary owner: National Aquarium of New Zealand, Napier City Council
- Primary source: https://www.nationalaquarium.co.nz/visit/plan-your-visit/
- Data licence: Council and third-party copyright. See SKILL.md.
- Declared outbound hosts: www.nationalaquarium.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Use the opening hours panel with its explicit exception. The generic header
omits the exception. Compare the desktop and carousel versions of admission
and keeper talks. Free entry is given in an image alt attribute. Check the
linked resident rate terms before returning any result. Omit a named card or
talk if its two displays conflict or its details are incomplete. Reject
unrecognised sections and mismatched label sets. Read the caregiver rule
from the code of conduct, parking from the directions and access panels,
and lift and wheelchair information from the accessibility panel.

One record contains the verified categories and talks. Both pages are unpaginated.
The admissions and keeper talk counts are in `meta`. Each page carries its own
source and retrieval time. No update date is given for visitor information.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live with
Python 3. The fixtures use trimmed cards and times with a synthetic page
wrapper. JSON uses `scripts/provenance.py`. Invalid arguments exit 2, access
refusals 4, network failures 5 and changed or inconsistent data 6.

The aquarium’s robots.txt disallows automated access to these pages for named crawlers.
