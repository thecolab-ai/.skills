# Reading TAIC pages

- Source: https://taic.org.nz/inquiries-recommendations
- Authentication: none
- Last verified: 2026-12-23

The register search uses the public HTML page. The form's full-text field can match material outside a title, including references in related inquiries. Search numbering starts at zero upstream and each page holds up to twelve cards. The CLI checks the displayed range, total, card count and next link before returning any results.

Read the displayed calendar dates directly. TAIC's HTML time attributes can include a noon UTC timestamp for an incident whose actual time is unspecified. The dates describe the incident and publication, never the age of the index. The register supplies no freshness guarantee.

The individual page's report panel is separate from other PDF links such as protection orders. A dated inquiry can have an empty download panel, including for overseas assistance and some historical records. A missing panel or an unreadable link gives a schema error. Check the inquiry URL directly in that case.

TAIC robots.txt excludes /search/ and /search? paths, while this skill uses the inquiries directory.

On 26 December 2026, the search for `zzzxqnomatch93` returned a blank Search results section, both alone and with rail and published selected. The two empty fixtures retain the title, controls and section. AO-2026-011 had an empty download panel. A missing section, an unfamiliar count or a redirect that loses search parameters is an error.
