# Source notes

- Primary owner: Lotterywest
- Primary source: https://www.lotterywest.wa.gov.au/games/scratch-n-win
- Data licence: All rights reserved
- Declared outbound hosts: www.lotterywest.wa.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public catalogue embeds the initialTiles array in the game search
component. One GET reads all supplied tiles. The optional second GET
uses a verified game slug on the same host. Verify the canonical URL
and heading, then read the prize grid, game number, overall odds and
claim notices. No page code is executed.

A listing can describe an ended game, even with isExpired false. Do not
derive a sales status from that field. Publication cadence is unknown.
Flag missing counts and skip damaged entries. Unexpected pagination or
failed retrieval is an error. Fixtures use synthetic games and numbers
in reduced markup from the two page types.
