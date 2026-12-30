# Source notes

- Primary owner: Dunbar Sloane
- Primary source: https://auctions.dunbarsloane.co.nz/previous-auctions
- Data licence: Unknown. Copyright Dunbar Sloane.
- Declared outbound hosts: auctions.dunbarsloane.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The recent index is a single list. The public /{sale}/catalogue search
uses text and page. Numbering starts at 1. The source can substitute its
last page when a number is too large. Check the echoed search and page.
The site reports a lot total for single pages. Multi-page responses show
page count only, so total is null. page_entries includes skipped cards.
paging_complete marks the end of the list. Pages can change between calls.
The optional local filter reads the same unfiltered page as browsing.
It checks visible titles or descriptions only. The site's text search can
return other lots and can give different counts with and without macrons.
Closing labels are copied from timed lot cards. The site prints NZST
even on some summer dates, so no time zone conversion is attempted.

There is no update timestamp. Preserve the sale date labels. A catalogue
can outlast its entry on the index. Availability of older results varies.
The fixture trims a search to two lots and adjusts its count.

Run scripts/test_contract.py offline and scripts/smoke_test.py for one
catalogue search. scripts/provenance.py supplies JSON envelopes.

A confirmed empty search succeeds with a note about coverage. Missing or conflicting results exit 6.
