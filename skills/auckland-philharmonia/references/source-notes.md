# Source notes

- Primary owner: Auckland Philharmonia
- Primary source: https://aucklandphil.nz/experience-akl-phil/whats-on/
- Data licence: © Auckland Philharmonia, all rights reserved
- Declared outbound hosts: aucklandphil.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public calendar returns HTML cards, with more at page/2/ and subsequent pages. Stop only at an intact blank concert list with the right page number after a page of concerts. Reject a blank page if earlier pages advertised more pages or performances than were read. A blank first page is an error, since the site prints no notice. A blank page after a full page of 20 leaves paging_complete false. On verification, three pages held 20, 20 and 10 performances and page 4 was empty. Reject repeated links or sessions, invalid weekdays, partial cards and pagination beyond ten populated pages. Read the primary date and venue together on each card. Additional-date popovers can refer to other venues.

The publisher does not state when the listing was updated. latest_data stays null. Use the individual performance date and check the concert link. [Terms](https://aucklandphil.nz/terms-conditions/) do not grant an open licence. The fixture trims card markup and substitutes example values.

Auckland Philharmonia robots.txt excludes /search/ and asks for at least 10 seconds between requests, including separate runs.
