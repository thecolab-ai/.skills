# Source notes

All sources were checked live on 22 December 2026. Clutha's map and the Rotorua, Taupō, Western Bay of Plenty and Invercargill notice pages answered only from a New Zealand connection.

- Primary source: https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/LINZ_NZ_Addresses/FeatureServer/0
- Authentication: none
- Last verified: 2026-12-22
- Declared outbound hosts: api2.hcc.govt.nz, apps.dunedin.govt.nz, cdc.govt.nz, data.napier.govt.nz, gis.cluthadc.govt.nz, gis.rdc.govt.nz, gis.selwyn.govt.nz, gisservices.waimakariri.govt.nz, hamilton.govt.nz, kerbsidecollective.co.nz, services-ap1.arcgis.com, services.arcgis.com, services1.arcgis.com, services3.arcgis.com, services5.arcgis.com, services7.arcgis.com, services9.arcgis.com, swdc.govt.nz, www.cluthadc.govt.nz, www.dunedin.govt.nz, www.gdc.govt.nz, www.goredc.govt.nz, www.hastingsdc.govt.nz, www.huttcity.govt.nz, www.icc.govt.nz, www.kaipara.govt.nz, www.mdc.govt.nz, www.mstn.govt.nz, www.napier.govt.nz, www.pncc.govt.nz, www.qldc.govt.nz, www.rotorualakescouncil.nz, www.selwyn.govt.nz, www.southlanddc.govt.nz, www.tararuadc.govt.nz, www.taupodc.govt.nz, www.tcdc.govt.nz, www.waikatodistrict.govt.nz, www.waimakariri.govt.nz, www.wdc.govt.nz, www.westernbay.govt.nz. Council home pages in this list are only linked, not fetched.

## How an address is found

- LINZ NZ Addresses, CC BY 4.0. Queries are sent in the request body.
- The street number and road must match in full. Any suburb, town or council words must also match. All matches are returned.
- The LINZ territorial authority picks the council source. The LINZ point finds the collection area or road.
- Council address services are asked for the same number and road. Answers for other addresses are dropped. Western Bay collection records must also carry the valuation reference asked for and be within 200 metres of the LINZ point.
- For Hamilton, Waikato District, Napier and Hastings, every place word in the council's answer must belong to the LINZ address, and must not fit another LINZ address with the same street and number.
- Hastings often uses another locality name: LINZ puts 236 Middle Road in Pūkahu, the council in Havelock North. Then the answer is used only if Hastings' property map shows the same address and legal description at the LINZ point: https://services1.arcgis.com/8L3DQUzjrkgEmDpQ/arcgis/rest/services/HDC_NCC_AddressesLegal/FeatureServer/1 (Hastings and Napier properties, no licence stated, last edited July 2026). A warning says when this was used. Waikato District publishes nothing similar, so there the address is refused.

## Council sources

| Council | Source | Data licence |
|---|---|---|
| Hamilton City | https://api2.hcc.govt.nz/FightTheLandFill/get_Collection_Dates | Not stated by the source |
| Waikato District | https://www.waikatodistrict.govt.nz/widgetApi/RubbishAndRecyclingCollections/search | Not stated by the source |
| Western Bay of Plenty District | https://kerbsidecollective.co.nz/wp-json/wbop/v1/addressInfo2 | Not stated by the source |
| Rotorua District | https://gis.rdc.govt.nz/server/rest/services/Core/RdcServices/MapServer/160 | Not stated by the source |
| Palmerston North City | https://services.arcgis.com/Fv0Tvc98QEDvQyjL/arcgis/rest/services/REFUSE_CollectionAreas/FeatureServer/0 | CC BY 4.0, subject to the council's terms (stated on the layer) |
| Thames-Coromandel District | https://services5.arcgis.com/MYtLmLEStmKgdmln/arcgis/rest/services/TCDC_Solidwaste/FeatureServer/2 | Council disclaimer only; no reuse licence stated |
| Dunedin City | https://apps.dunedin.govt.nz/arcgis/rest/services/Public/Refuse_Collection_Property/MapServer/1 | Not stated by the source |
| Selwyn District | https://gis.selwyn.govt.nz/arcgis/rest/services/SDC_Public/Refuse_address/MapServer/0 | Not stated by the source |
| Napier City | https://data.napier.govt.nz/regional/ncc/widgets/collectiondays/do_collectiondays.php | Not stated by the source |
| Hastings District | https://data.napier.govt.nz/regional/hdc/widgets/collectiondays/do_collectiondays.php | Not stated by the source |
| Masterton District | https://services.arcgis.com/A7cbKwgfOOpgi0u0/arcgis/rest/services/Shared_RubbishRecyclingCollection_Base/FeatureServer/0 | Not stated by the source |
| Carterton District | https://services.arcgis.com/A7cbKwgfOOpgi0u0/arcgis/rest/services/Shared_RubbishRecyclingCollection_Base/FeatureServer/0 | Not stated by the source |
| South Wairarapa District | https://services.arcgis.com/A7cbKwgfOOpgi0u0/arcgis/rest/services/Shared_RubbishRecyclingCollection_Base/FeatureServer/0 | Not stated by the source |
| Invercargill City | https://services3.arcgis.com/v5RzLI7nHYeFImL4/arcgis/rest/services/SouthlandRefuseCollectionDays/FeatureServer/0 | CC BY 4.0 (stated on the layer; attribute the three Southland councils) |
| Southland District | https://services3.arcgis.com/v5RzLI7nHYeFImL4/arcgis/rest/services/SouthlandRefuseCollectionDays/FeatureServer/0 | CC BY 4.0 (stated on the layer; attribute the three Southland councils) |
| Gore District | https://services3.arcgis.com/v5RzLI7nHYeFImL4/arcgis/rest/services/SouthlandRefuseCollectionDays/FeatureServer/0 | CC BY 4.0 (stated on the layer; attribute the three Southland councils) |
| Waimakariri District | https://gisservices.waimakariri.govt.nz/arcgis/rest/services/KerbsideCollection/KerbsideCollection/MapServer/2 | Not stated by the source |
| Manawatu District | https://services9.arcgis.com/CzWZ8m5FuciqBibe/arcgis/rest/services/Refuse_Recycling_Collection_Day/FeatureServer/0 | Not stated by the source |
| Taupo District | https://services7.arcgis.com/S7DHOirgbYgdtrbR/arcgis/rest/services/Refuse_Collection/FeatureServer/0 | CC BY 4.0 (stated on the layer) |
| Whangarei District | https://services1.arcgis.com/RfTgcgHraFPg7Fq4/arcgis/rest/services/RubbishCollectionAreasDay/FeatureServer/0 | Council disclaimer only; no reuse licence stated |
| Kaipara District | https://services9.arcgis.com/DUYVFPAJ5YcaFDs0/arcgis/rest/services/Kaipara_District_Refuse_Collection_Areas_DRAFT/FeatureServer/0 | Council disclaimer only; no reuse licence stated |
| Lower Hutt City | https://services1.arcgis.com/DlsnLEhGfXazS5Er/arcgis/rest/services/Rubbish_and_recycling_collection_days/FeatureServer/0 | Not stated by the source |
| Queenstown-Lakes District | https://services1.arcgis.com/9YyqaQtDdDR8tupG/arcgis/rest/services/Kerbside_Collection_days/FeatureServer/27 | Council copyright; reasonable use permitted (see the layer's terms) |
| Tararua District | https://services-ap1.arcgis.com/ry1jWJjaLhqVCFK6/arcgis/rest/services/TDC_Rubbish_Days/FeatureServer/0 | CC BY (stated on the layer) |
| Gisborne District | https://services7.arcgis.com/8G10QCd84QpdcTJ9/arcgis/rest/services/refuse_recycling/FeatureServer/1 | CC BY 4.0 (stated on the layer) |
| Clutha District | https://gis.cluthadc.govt.nz/arcgis/rest/services/RefuseRecycling/MapServer/1 | Not stated by the source |

`meta.latest_data` and `data_date` give the day the council last edited its map layer, in New Zealand time. It is not the date a collection was planned. Address services and most council-run map servers publish no date. A warning appears when a layer is over a year old: on 22 December 2026 those were Gisborne (2019), Lower Hutt (2024), Manawatū, Whangārei and Taupō (2025).

## Holiday behaviour found on 22 December 2026

| Source | What it did |
|---|---|
| Hamilton service | Moved Friday collections to Saturday 26 December and 2 January, matching the council's notice. |
| Waikato District service | Still listed 25 December. The notice moves Raglan to 24 December and the rest to 26 December. |
| Western Bay of Plenty service | Still listed 25 December and 1 January. The notice moves both to Saturday. |
| Rotorua map | Moved Christmas correctly, but also moved every Tuesday to Friday collection in New Year week. The council's page says "No change to collections over the New Year". |
| Napier and Hastings services | Give weekdays only. Their notices move Friday to Saturday. |
| Taupō notice | Moves Friday collections a day earlier. |
| Invercargill notice | Moves the whole week of 4 January a day later. |
| South Wairarapa notice | No change from 28 December to 1 January, then a day later from 4 to 8 January. |
| Waimakariri page | Gives a standing rule without dates. |
| Gisborne map | Says rubbish is still collected on public holidays, in data last edited in 2019. |

Notices are found by the text around them. If a page changes, or its weekday and date pairs do not fit the current season, the skill reports `not_checked`.

National holidays are worked out in `scripts/holidays.py`, with Matariki dates to 2035 from the Matariki public holiday Act. They only trigger warnings and never move a date.

Carterton's holiday page has a new address each summer, so it is not read. For summer 2026/27 it is https://cdc.govt.nz/holiday-hours-services-for-summer-2026-27/.

## Things that can mislead

- Napier's service answers "No Collection" for a property it does not know. The skill rejects an answer that does not repeat the address.
- Hastings' collection service can answer for a neighbouring number: asked about 1627 Middle Road, it names 1577. The skill gives no day.
- Hastings has pairs of different properties with the same address text, such as 1826 State Highway 2 HAWKES BAY. Only the legal description tells them apart.
- Hamilton answers HTTP 404 with "No schedule found for address" when it has no match. Any other 404 is an error.
- Dunedin's week codes (`y`, `n`, `b`, `c`) are not explained by the council, so they are returned as published. The root page of its map server says the site is not available to the public, although this layer answers.
- Property details such as valuation number, legal description, rating category and assisted-service flags are never returned.
- Kaipara's layer has DRAFT in its web address.

## robots.txt

No council service or notice page used here is disallowed for general agents; the Rotorua, Taupō, Western Bay and Invercargill sites ask for 7 seconds between requests, and this skill reads one page per command. `services*.arcgis.com`, Rotorua, Selwyn, Waimakariri, Clutha, Napier (data) and Hamilton (API) publish no robots.txt.

## Not covered

Tauranga (multi-step form), Porirua (robots.txt disallows the map server), New Plymouth (incomplete security certificate), Central Otago (needs a key from the council's app), and councils with no source found.
