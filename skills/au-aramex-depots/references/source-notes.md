# Source notes

- Primary owner: Aramex Australia
- Primary source: https://www.aramex.com.au/contact-us/aramex-depot/
- Data licence: Aramex Australia copyright, see SKILL.md
- Declared outbound hosts: www.aramex.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Check the state lists against the directory footer, then resolve only
the matching first-party link. Validate the depot name and state on
the detail page. Accept variant labels only for the verified name,
state and URL. Maryborough separates two entries by a line break in
one cell. Read the contact address and trading hours without
hidden comments. The map is unused because the Mackay longitude has
additional text. No publication schedule or effective dates found.

The fixture uses trimmed directory links and hours markup with an
invented address and times. Run scripts/test_contract.py offline and
scripts/smoke_test.py for a live directory and Sydney depot check.
