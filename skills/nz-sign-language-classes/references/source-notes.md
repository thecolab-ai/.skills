# TeachSign public class directory

- Source: https://www.teachsign.org.nz/learners/nzsl-class-listings
- Authentication: none
- Last verified: 2026-12-27

Read the public directory and validate each numbered page, offset,
next link and card count against the stated total. No publication
date or guaranteed update schedule. The course date range belongs
to each listing. Preserve separate cards and flag differing weekdays.
The fixture retains trimmed public card markup with invented details.
No teaching resources are downloaded.

An explicit zero count on the first page with no cards, paging or error
messages returns an empty list. Check `meta.skipped_count` and `meta.skipped` for unreadable
cards. Unverified directories and misses with skipped cards exit 6.
A filter miss on a fully read populated list exits 2.

Extract only recognised term dates, weekday/time ranges, unconfirmed
starts and beginner mentions from course overviews. Warn about years
mentioned on undated cards. A weekday hit may be an endpoint only.
Omit overview prose, contact details and registration information.
