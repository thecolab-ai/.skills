# Source notes

- Primary owner: Pace Athletic
- Primary source: https://www.paceathletic.com/
- Data licence: Personal, non-commercial use only. See SKILL.md.
- Declared outbound hosts: www.paceathletic.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read predictive product suggestions from `/search/suggest.json` and
the option list from `/products/{handle}.json`. Reject lists reaching
250 variants as potentially truncated. The feed can localise prices
to the requesting region, so no price fields are used.

Read `/products/{handle}?variant={id}` for the store panel. Check the
canonical URL, panel ID, product title and option text against the feed.
Use each pickup-location row, since the introductory text may name only
one store even when several list stock. Reject unknown or contradictory
labels for that branch. Keep any “Usually ready” text only from that
branch's available row. Omit all rows sharing an ambiguous ID or branch
name. A list without any verified rows fails unless suggestions are explicitly
empty. No documented update cadence. No caching. Fixtures retain trimmed
field and element structure with substitute examples.

The feed’s updated_at follows request time, so product and stock update dates are unknown.

An empty suggestion list succeeds (exit 0). It leaves catalogue coverage unknown.
