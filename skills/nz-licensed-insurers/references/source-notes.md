# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/regulation-and-supervision/cross-sector-oversight/registers-of-entities-we-regulate/register-of-licensed-insurers
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET using RBNZ’s required automated agent format. Check both
header rows and the ten cells per company. The first date is the licence
effective date in day/month/year order. Parse all three ratings and five
exemption columns before filtering. Keep internal spaces such as a spaced
plus sign. Resolve a triple asterisk against the provisional licence footnote.
`insurers.html` retains table structure with invented names, dates, ratings
and exemption markers. `register-2026-12-15.html` retains all 79 rows of
the public register retrieved 26 December 2026, with navigation, links and
formatting trimmed. Source and copyright owner © Reserve Bank of New Zealand.
The source takes no name query. A local search for `ZZZZnomatch9999`
returned zero matches after validating the full register.

RBNZ publishes no independent row total. Check for duplicate names and
reject shrinkage below the 79 rows seen at verification pending review.
A missing row offset by an addition may be undetectable. Reject future
updates and warn on ages over 180 days as a conservative safeguard. A valid
unmatched name returns zero rows only after a complete parse and leaves
licensing unknown. If an individual entry fails validation, retain the
readable matches and flag the skipped legal name or body row number.
Fail with exit 6 if no readable match remains on a partial register.
Reject redirects with query parameters. Exit 2 for
invalid names, 4 for blocks or rate limits, 5 for other
network errors and 6 for changed or incomplete data.

RBNZ robots.txt disallows all paths for named AI agents including Claude-User, ChatGPT-User, Google-Agent and Perplexity-User and training crawlers including GPTBot and ClaudeBot, and sets `Content-Signal: search=yes,ai-train=no,use=reference` for `User-agent: *`.
