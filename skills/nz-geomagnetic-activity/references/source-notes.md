# University of Otago MANA

- Authentication: none
- Last verified: 2026-12-23

The [local H30 plots](https://solartsunamis.otago.ac.nz/mana/data/) pair six
station labels with TSV files on the [project data site](https://solartsunami.otago.ac.nz/data.html).
The plot parses Date and Time as UTC. The separate national slider ignores
trailing zeros and can include future slots. The CLI only uses station files
and flags zero, future, conflicting or unrecognised values as unavailable.
The 0–10 range check (excluding zero) is a parser guard. Fractional index
values are preserved. No H or dH chart offsets or national average are used.

The [rules of the road](https://solartsunami.otago.ac.nz/data/policy.html)
require acknowledgement. No commercial use without prior agreement.
Quicklook products are for reference only and excluded from publication
or dissemination. For other magnetic field data the team asks for contact
and advance copies before publication or presentation. No guarantee of
fitness for purpose. The fixture keeps the file header with synthetic rows
to avoid bundling restricted products.

A header without usable readings exits 6. Activity remains unknown.
