# Source notes

- Primary owner: Ministry for the Environment
- Primary source: https://arcgis.mfe.govt.nz/image/rest/services/Unrestricted/MfE_CMIP6_NZ_Climate_Projections/ImageServer
- Declared outbound hosts: arcgis.mfe.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-22

- **Service:** https://arcgis.mfe.govt.nz/image/rest/services/Unrestricted/MfE_CMIP6_NZ_Climate_Projections/ImageServer, run by the Ministry for the Environment. The host has no robots.txt (404).
- **Data:** six global climate models (CMIP6), scaled down to a 5 km grid by NIWA, now part of Earth Sciences New Zealand. Layers marked "MMM" are the average across models. The service does not publish the spread between models.
- **Licence:** the service's own item information states "Creative Commons Attribution 4.0 International by Ministry for the Environment" and credits NIWA. The Climate Data Initiative's acceptable use policy (https://climatedata.environment.govt.nz/acceptable-use-policy.html) bars misuse, including "an unreasonable load on the website". The skill makes one request per topic, one after another, and keeps answers for 30 days because the data is static.
- **Official map:** https://map.climatedata.environment.govt.nz

## How the data is organised

The service holds 3,128 layers. Each is one variable, season, baseline, period and scenario. `base_data` layers hold the modelled baseline. `change_data` layers hold the change from it. The skill asks for named layers and checks that every value pairs with its layer, that only one baseline came back, and that units are as expected.

| Topic | Source codes | Seasons |
|---|---|---|
| frost | FD, TNn | annual; FD also by season |
| heat | TX25, TX30, TXx, T | annual, and by season where listed |
| rain | PR, RR1mm, RR25mm, R99pVAL | annual and by season |
| drought | PEDsrad, DD1mm | PEDsrad annual only |
| growing | GDD5, GDD10 | annual only |

If the source has no seasonal layer for a variable, the answer is marked `PARTIAL` and names it.

Left out: wind, humidity, sunshine and heating or cooling degree days, and layers for warming levels of 1.5, 2 and 3 degrees.
