# NZRAB source notes

- Authentication: none
- Last verified: 2026-12-27

Source is the New Zealand Registered Architects Board
[public search](https://www.nzrab.nz/Search/). Read-only HTTPS GET to
www.nzrab.nz, no authentication, cookies, forms or caching. Reuse licence and
update schedule unknown. No update stamp appears on the results or detail page.
The initial registration date describes the individual record only.

The architect search uses /Search/Architect.aspx?ss= with a name or number.
Validate the echoed search, four table columns, repeated links per record and
both page controls. Further pages require form submission. An enabled Last
link means partial results with an unknown total. On a single page the total
counts the displayed rows. For an exact number read /Search/ArchitectDetail.aspx?r=
from the validated result and require its number and current status to agree.

Fixtures trim the markup and substitute fictitious names, numbers and dates.
No profiles or contact information are stored. Blocked requests, incomplete
markup, conflicting records and unavailable sources produce errors.

A confirmed empty search can trigger one alternate spelling. Both searches must echo their own query. Unreadable records on a name search are flagged by number or row position. A number lookup still requires one unambiguous record.
