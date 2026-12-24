# Source notes

- Primary owner: PSW
- Primary source: https://psw.com.au/collections
- Data licence: No open licence identified
- Declared outbound hosts: psw.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the 380-card A–Z directory (observed 23 December 2026). Check its
outer article count and match each school link to the ordered favourites
button handles. Require unique handles, no next-page links and at least 340 cards.
For uniforms, fetch only a school link from that directory with an optional
page number. Check canonical URL, school heading, active AUD currency,
published item total, page links and every grid card. No update date or
cadence is stated. Omit `latest_data` and keep both UTC retrieval times.

Use the regular price or both endpoints of the visible price range. PSW's
generic product JSON and URLs without the school path can show lower
amounts. Preserve the school-specific product links. The variant selected
by a link may be just one of several sizes. Preorder markup can be present
even when hidden. Do not use it as an inventory signal.

[Terms and conditions](https://psw.com.au/pages/privacy-policy) address
purchases. Fixtures use reduced card markup with example school names and
substituted IDs. No photos, logos or product descriptions are bundled.
