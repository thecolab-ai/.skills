# Affiliated club directories

- Primary source: https://www.cyclingnewzealand.nz/clubs-and-licences/
- Authentication: none
- Last verified: 2026-12-23

One GET to the requested 2027 club page on https://www.cyclingnewzealand.nz/
reads gallery cards under region headings. Ignore duplicate accessible
labels. Preserve the visible club title and any HTTP(S) destination,
dropping query parameters other than the public page selector `sk`.
Never follow third-party links or submit registration forms.

An unknown region or name gives exit 2. Blocked requests return 4 and
other network failures 5. Missing headings, conflicting cards, a different
edition, pagination or changed markup return 6. The fixture retains two
directory entries and the RTX region headings without images.
