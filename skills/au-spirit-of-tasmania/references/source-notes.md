# Source notes

- Primary owner: TT-Line Company Pty Ltd
- Primary source: https://www.spiritoftasmania.com.au/sailing-information/sailing-schedule/
- Data licence: All rights reserved, see TT-Line terms in SKILL.md
- Declared outbound hosts: www.spiritoftasmania.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The schedule modal reads the public
[14-day feed](https://www.spiritoftasmania.com.au/wp-json/sot/v1/sailings?route=both&days=14).
Its four-day view uses the same fields. The feed labels calendar dates
with UTC midnight timestamps. Slot times are local wall times. Both
directions must cover the whole window. Check the feed's port codes against
the route before returning origin_code and destination_code. A damaged date
skips both slots at its position. If duplicate dates disagree on a slot,
that slot is also uncertain on the stated date. The warning identifies them by expected
port, date and period. A null day or night slot has
no listed sailing. Check window dates against generation time and warn on feeds older than the stated 300-second TTL.
The synthetic fixture exercises overnight travel and cancellations. The
trimmed 26 December 2026 reply has null day and night slots in both directions
followed by populated slots for 27 December. Tests extend the two days to the
required 14-day window.
