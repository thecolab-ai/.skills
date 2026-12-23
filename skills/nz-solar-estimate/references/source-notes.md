# Source notes

- Primary owner: European Commission Joint Research Centre
- Primary source: https://re.jrc.ec.europa.eu/pvg_tools/en/
- Data licence: free with no restriction on use; acknowledge PVGIS © European Union, Joint Research Centre
- Declared outbound hosts: re.jrc.ec.europa.eu, joint-research-centre.ec.europa.eu (licence link only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-22

## Endpoint

`https://re.jrc.ec.europa.eu/api/v5_3/PVcalc` with `lat`, `lon`, `peakpower`, `loss`,
`angle`, `aspect`, `mountingplace`, `usehorizon=1` and `outputformat=json`. Documented at
<https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/getting-started-pvgis/api-non-interactive-service_en>.

## Traps

- `aspect` counts from south: 0 south, 90 west, -90 east, 180 north. Sending 0 for
  north gives 4,391 kWh for 5 kW in Auckland instead of 7,101. The CLI takes compass
  directions and converts them.
- PVGIS echoes due north as -179. The CLI checks that the echoed place, size, slope,
  loss and direction match the request, and fails if they do not.
- `optimalangles=1` returned a flat panel for Dunedin (5,433 kWh) when 40 degrees
  north gives 6,821, so it is not used.
- A point over the sea returns HTTP 400.
- For New Zealand it uses the ERA5 weather database, 2005 to 2023.
- In research on 22 December 2026, flat-plane sunlight at four New Zealand cities was
  2 to 6% above NASA POWER.
- Twelve months must add up to the year within 1%.
