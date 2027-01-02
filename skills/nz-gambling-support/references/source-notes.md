# Source notes

- Primary owner: Health New Zealand | Te Whatu Ora
- Primary source: https://www.safergambling.org.nz/api/services/list
- Data licence: none stated; credit the source and quote only what is needed
- Declared outbound hosts: www.safergambling.org.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

The feed is JSON, needs no key and is what the [public page](https://www.safergambling.org.nz/taking-action/services-near-you)
loads. The [privacy policy](https://www.safergambling.org.nz/privacy-policy) names the operator, and
[robots.txt](https://www.safergambling.org.nz/robots.txt) does not exclude the feed or the page.
Checked 2026-12-30: 72 listings, 13 regions, no dates on any listing.

## Shape and traps

- `items[].term` is a string key into `regions`, which holds `lbl` (name) and `reo` (Māori name).
- The top-level `phone`, `email` and `website` are `false`. The contacts are HTML in `features[]` as `k` (label) and `v`.
  Labels vary ("Free phone", "Free Phone", "Mt Wellington Office", "Availability Westport") and can repeat.
- The `kw` field loses macrons, so search uses the real text.
- Some links are malformed: an email address written as a web link, a bare `5819`, and Outlook "safelinks" that wrap the
  real address and carry a staff member's email. The CLI unwraps safelinks and drops links that are not plain web addresses.
- Mapu Maia's free text number was 3022 in Auckland and 3002 in other regions on 2026-12-30. The CLI reports such
  differences and does not pick one.
- `--mentions` patterns are in `MENTIONS` in `scripts/cli.py`. "Please phone for an appointment" is not phone counselling,
  but a listing that calls itself or its number a "Helpline" is phone support.
  Chat and text also count when the listing has a contact labelled for them. "Fax" and "Address" do not count.
