# Source notes

Last verified: 2026-12-22
Authentication: none

## MET Norway Locationforecast 2.0

- Endpoint: `https://api.met.no/weatherapi/locationforecast/2.0/complete?lat=&lon=`
- [Documentation](https://api.met.no/weatherapi/locationforecast/2.0/documentation),
  [terms of service](https://api.met.no/doc/TermsOfService)
- The terms require an identifying User-Agent with contact details, at most four
  decimals in coordinates (the CLI truncates), caching, and no repeat request before
  the `Expires` time, seen about 30 minutes ahead.
- `next_1_hours` and `next_6_hours` overlap. The CLI returns the shorter period only.
- `latest_data` is the model's `updated_at` time.

## NASA POWER daily point API

- Endpoint: `https://power.larc.nasa.gov/api/temporal/daily/point`, community `AG`,
  time standard `LST`. [Documentation](https://power.larc.nasa.gov/docs/services/api/temporal/daily/)
- `-999` marks a missing value. The CLI returns null.
- `nasa_input_models` lists the models NASA used. Recent days come from
  near-real-time inputs, so they can differ from the values NASA publishes later.
- `latest_data` is the newest day with any value. Each field has its own `latest_date`.
- East of the date line, POWER's solar date runs one day behind the local calendar
  date. For the Chathams the CLI asks for the day before and relabels it. Checked on
  2026-12-22 by comparing 179.9 and -179.9 degrees.
- NASA says requests can take up to a minute, so this call has a 60-second timeout.

| Field | POWER name | Unit |
|---|---|---|
| rain_mm | PRECTOTCORR | mm/day |
| temp_mean_c, temp_min_c, temp_max_c | T2M, T2M_MIN, T2M_MAX | C |
| dew_point_c | T2MDEW | C |
| relative_humidity_pct | RH2M | % |
| wind_2m_ms, wind_10m_ms | WS2M, WS10M | m/s |
| solar_mj_m2 | ALLSKY_SFC_SW_DWN | MJ/m2/day |
| surface_pressure_kpa | PS | kPa |

## Gauge test

Season rain from 1 September to 20 December 2026, over days both sources had.
Gauge totals came from council and research stations.

| Gauge | Gauge mm | POWER difference |
|---|---|---|
| Dargaville | 198 | -2% |
| Gisborne Airport | 129 | +22% |
| Patea | 347 | -11% |
| Makino | 331 | -24% |
| Tauherenikau | 272 | -14% |
| Homebush (9 days missing) | 182 | +19% |
| Blenheim | 140 | +60% |
| Wallacetown | 455 | +3% |
| Ridgens Road | 189 | +14% |

Growing degree days (base 10 from 1 September) were 11% to 21% lower than two
stations measured.

## Calculated fields

- `growing_degree_days_calculated`: `max((max + min) / 2 - base, 0)`, method 1 in
  McMaster and Wilhelm (1997), Agricultural and Forest Meteorology 87, 291-300.
- `reference_evapotranspiration_mm_calculated`: equation 6 of
  [FAO Irrigation and Drainage Paper 56](https://www.fao.org/4/x0490e/x0490e00.htm),
  for short grass, with soil heat flux set to zero. Inputs are POWER's temperature,
  dew point, 2 m wind, solar and surface pressure. The offline tests reproduce FAO's
  example 18. It is a reference value, not water use for a crop or paddock.
- Both are null on any day an input is missing.
