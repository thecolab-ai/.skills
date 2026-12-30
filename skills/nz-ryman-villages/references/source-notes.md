# Source notes

- Primary owner: Ryman Healthcare
- Primary source: https://www.rymanhealthcare.co.nz/retirement-villages
- Data licence: © Ryman Healthcare. No open licence identified.
- Declared outbound hosts: www.rymanhealthcare.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET retrieves the directory cards and map JSON. Match visible entries by village name because ordering differs. Check region, address, development label and option tags against each other. Skip all cards sharing a name or resolved link. Report unmatched cards and unpaired map records separately. Read the phone only when its visible digits and card call link agree, ignoring spacing. The map sales number can differ. Use the card link as published. Relative links are resolved against the Ryman NZ site. The map can use another path to the same village. No refresh cadence is stated.

The fixture uses trimmed card markup and map fields for two public villages. It omits images, phone numbers and internal metadata. Run scripts/test_contract.py offline and scripts/smoke_test.py for an Auckland search.

A directory with no village cards exits 6, because the page has no message that confirms zero villages.
