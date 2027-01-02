# Environment Canterbury wind layer

- Layer: <https://gis.ecan.govt.nz/arcgis/rest/services/Public/Wind_Gauge_Data/MapServer/0>
- Service description: "Live Wind Gauge Data (every 10 min) for a selected set of monitoring gauges."
- Authentication: none. Last verified: 2026-12-30
- Terms: the [Canterbury Maps open data page](https://canterburymaps.govt.nz/help/open-data/) licenses its data under CC BY 4.0 unless stated otherwise. The [developer page](https://canterburymaps.govt.nz/help/connect-to-our-services/) invites direct connections to this server. `gis.ecan.govt.nz/robots.txt` answers 404.

The layer holds one row for each of seven stations. On 30 December 2026 all seven were read.

| Station | Newest reading (NZ date) |
|---|---|
| Woolston, Geraldine, Kaiapoi, Rangiora | 30 December 2026, under 10 minutes old |
| Ashburton | 5 November 2025 |
| St Albans | 18 November 2020 |
| Washdyke | 15 April 2019 |

- `date_time` is true UTC: a reading marked 07:30 was there at 07:37 UTC.
- `windspeed_kph` names its unit, so it is the one used. `windspeed` has no unit but fits metres per second. `windmax` has no unit or explanation and is not passed on.
- `winddirection` is -9999 when missing. The compass point beside it then says "N" wrongly, so both become null.
- A reading more than 60 minutes old is not treated as current. That is this skill's own limit, six missed updates.

The fixture is one real set of all seven rows. No personal data.
