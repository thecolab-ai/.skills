# Reading TAIC pages

- Source: https://taic.org.nz/inquiries-recommendations
- Authentication: none
- Last verified: 2026-12-23

The register search uses the public HTML page. The form's full-text field can match material outside a title, including references in related inquiries. Search numbering starts at zero upstream and each page holds up to twelve cards. The CLI checks the displayed range, total, card count and next link before returning any results.

Read the displayed calendar dates directly. TAIC's HTML time attributes can include a noon UTC timestamp for an incident whose actual time is unspecified. The dates describe the incident and publication, never the age of the index. The register supplies no freshness guarantee.

The individual page's report panel is separate from other PDF links such as protection orders. A missing panel or a publication date without a readable report link gives a schema error. Check the inquiry URL directly in that case.
