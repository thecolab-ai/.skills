# Source notes

- Primary owner: Northern Territory Government (MyFuel NT)
- Primary source: https://myfuelnt.nt.gov.au/
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: myfuelnt.nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The homepage's All NT link loads one [public map](https://myfuelnt.nt.gov.au/Home/Results?Location=-19.23,133.21&FuelCode=ALL&Zoom=5) for all fuels and brands. Its `serverJson` input holds marker data. Decode HTML entities once and read JSON without running scripts. All filtering is local. The map has no next page. Check its search scope, nine region IDs, unique active outlets and fuel identities. Reject a label that identifies a different known fuel code. For a lookup by name, verify that the map still uses that name for the requested code. A renamed grade remains searchable by code. Exclude ambiguous duplicate IDs and fuels. Identify skipped records and flag unknown availability. A single missing region can be explained by an unreadable outlet with no region ID. Mark that map partial. Unexplained region gaps fail. Leave missing, zero and malformed prices unknown with an outlet and fuel warning. The publisher does not guarantee every outlet reports a price.

The [map code](https://myfuelnt.nt.gov.au/Scripts/Maps/map.js) selects entries from each outlet's `AvailableFuels`. Top-level outlet price and availability can be placeholders. Display a price only from the matching fuel's current Price when isAvailable is true. Exclude PriceScheduled and any hidden prices behind N/A. Only for explicit false availability, preserve the per-fuel UnavailableCode and UnavailableEta as published. An ETA is independent of the price date. See [About](https://myfuelnt.nt.gov.au/Home/About) and the [price field guide](https://consumeraffairs.nt.gov.au/_resources/documents/myfuel-nt/fuel-retailers/submit_fuel_price.pdf) for availability and units.

The JSON envelope uses `scripts/provenance.py`. NT data has no explicit price date in this view. The fixture uses observed map fields with illustrative prices and outlet details, expanded to nine test regions offline. No actual outlet records are bundled.

A lookup with no verified match exits 6 when records were skipped. A filter miss on a complete map exits 2.
