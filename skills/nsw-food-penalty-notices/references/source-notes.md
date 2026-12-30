# Source notes

- Primary owner: NSW Food Authority
- Primary source: https://www.foodauthority.nsw.gov.au/offences/penalty-notices
- Data licence: NSW attribution terms at https://www.foodauthority.nsw.gov.au/copyright
- Declared outbound hosts: www.foodauthority.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Includes material © State of New South Wales through the NSW Food Authority,
sourced from NSW Food Authority, www.foodauthority.nsw.gov.au.

The register showed 830 entries on 15 December 2026. Page numbers are
zero-based. Pages 0 and 1 held 50 each and page 16 held 30. Check the
current-page marker, totals, dates and unique notice links across pages.
During the 27 December check the unnumbered URL still showed the 15 December
edition. The numbered pager returned 825 entries dated 22 December across
17 pages. Request cache revalidation and start at `?page=0`. A later page
with an older date gets one retry. Reject any remaining mismatch.

Two different search URLs returned the same unfiltered page during
verification. Filter locally. Detail pages expose fields by machine name
and give no separate publication timestamp. The 28-day warning threshold
allows several missed weekly updates. A notice may expire or be withdrawn.

Fixtures retain trimmed HTML structure with synthetic field values.
Reuse exceptions and permission requirements appear in SKILL.md.

A search with no matches exits 0 only after scanning the whole register. An incomplete scan with no matches or an unverifiable register exits 6.

On 26 December 2026, `?s=zzqxnomatch38291` produced a title search miss
while the register still reported 825 notices. The trimmed reply in
`filtered-empty.html` must fail when reading an unfiltered register page.
