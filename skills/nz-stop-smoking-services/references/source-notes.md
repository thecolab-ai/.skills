# Source notes

- Primary owner: Health New Zealand | Te Whatu Ora
- Primary source: https://www.smokefree.org.nz/api/services/list
- Data licence: none stated; credit the source and quote only what is needed
- Declared outbound hosts: www.smokefree.org.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

The feed is JSON, needs no key and is what the
[public page](https://www.smokefree.org.nz/quit/help-and-support/find-a-stop-smoking-service) loads.
[robots.txt](https://www.smokefree.org.nz/robots.txt) does not exclude either. The
[privacy statement](https://www.smokefree.org.nz/privacy) describes an optional quit coach form, which this skill never uses.
Checked 2026-12-30: 25 listings, 16 regions, 20 branches, no dates on any listing.

## Shape and traps

- `items[].term` is a string key into `regions`, which holds `lbl` (name) and `reo` (Māori name).
- `phone`, `email` and `website` are plain strings. `body` is HTML. `features` is empty and `locality` is null everywhere.
- Some phone numbers carry zero-width or repeated spaces, which are cleaned. Vanity numbers keep their letters.
- `kw` loses macrons, so search uses the real text.
- Branch names can be a town, a health organisation or the region, and one is misspelt at the source ("Easten Bay").
- `--mentions` patterns are in `MENTIONS` in `scripts/cli.py` and read the name and description only.
