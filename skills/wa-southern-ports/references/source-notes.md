# Source notes

- Primary owner: Southern Ports Authority
- Primary source: https://www.southernports.com.au/in-port/shipping-schedule
- Data licence: Copyright Southern Ports. Personal, non-commercial use only.
- Declared outbound hosts: www.southernports.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public page includes one unfiltered ShippingSchedule widget. Its dataUrl
points to the [public JSON feed](https://www.southernports.com.au/api/shipping-schedule).
The website pages a single list locally. Check both snapshots for equality
before filtering, as the feed supplies no independent count. Fail if they
change between requests or if any of the three ports is missing.

The feed's generatedAt and page's lastUpdated were null on verification.
Refresh cadence is unknown. Warn if the latest departed ETD is over
seven days old. ETD remains the field label even for departed
vessels. Clock values have no zone offset. Omit the volume column because
the table gives no clear unit across cargo and passenger vessels.

scripts/test_contract.py uses synthetic data. scripts/smoke_test.py also
checks the feed against the full public widget.
