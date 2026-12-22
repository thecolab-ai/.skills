# Property Rates NZ API notes

This skill has two routes: open council map layers for `rates --address`, and Auckland Council's rate-assessment endpoint for `rates PROPERTY_ID`.

## Address route: open council layers

Checked live on 22 December 2026 at public buildings. `scripts/councils.py` holds every layer URL and column.
The address is resolved by the `nz-place` CLI, then the layer is asked which rating units contain that point.

| Council | Layer | Data date |
|---|---|---|
| Auckland | `AGOL_RateAccountInfo1_gdb` | edited 9 June 2025; values as at 1 May 2024 and 1 June 2021 |
| Canterbury | Environment Canterbury `Public/Property_Details/MapServer/2` | `PublishDate` per row; most councils Oct to Dec 2026, Ashburton 2025, some Waimakariri rows from 2023 |
| New Plymouth | `OpenData_Cadastral` | edited 21 December 2026 |
| Stratford, South Taranaki | Taranaki Regional Council `Property_Rating` | edited 27 July 2026 |
| Dunedin | `Public/Rates/FeatureServer/0` | rating year 2026-2027 |
| Lower Hutt | `Hutt_City_Properties_view`, layer 1 | edited 21 December 2026 |

Traps:

- In the Auckland layer `CV` and `LV` are the 2021 values; `LCV` and `LLV` are the 2024 ones.
- `RATESASSESSMENTNUM` in the Auckland layer is the property ID the other route needs.
- Areas are in hectares for Canterbury, Dunedin, New Plymouth and Taranaki (checked against polygon area), and are converted to m².
- Values and rates are sometimes 0 or empty. 0 is returned as `null` and named in `zero_in_source`.
- The Auckland layer can take 5 to 11 seconds.
- `gis.ecan.govt.nz` and `apps.dunedin.govt.nz` serve no robots.txt.
- Not used on purpose: Environment Canterbury's `Beta/PropertySearchData` (2018 data), South Taranaki's own `Assessment`
  layer (it holds account balances), and Rangitīkei (its terms need permission).
- Council legal-description columns are free text and can hold names, so they are not requested.
- No open value layer was found for Wellington, Hamilton or Tauranga. Not every council was checked.

# Auckland property ID route

## Source and auth

- Council rates page: `https://www.aucklandcouncil.govt.nz/en/property-rates-valuations/find-property-rates-valuation.html`
- Public API: `https://experience.aucklandcouncil.govt.nz/nextapi/property/{propertyId}/rate-assessment`
- Property page: `https://www.aucklandcouncil.govt.nz/en/property-rates-valuations/find-property-rates-valuation/{propertyId}.html`
- Auth model: public browser bearer token extracted from the council page; no user credentials, API key, cookie, or login required
- The endpoint requires standard browser-like `User-Agent`, `Accept`, `Authorization`, `Origin`, and `Referer` headers

## Endpoint

`GET /nextapi/property/{propertyId}/rate-assessment`

Returns JSON with Auckland Council valuation and rates data for a single property.

### Response shape

```json
{
  "capitalValue": "1250000.00",
  "landValue": "750000.00",
  "valueOfImprovements": "500000.00",
  "totalRates": "3450.00",
  "valuationNumber": "2024001234",
  "rateAccountKey": "12344153300",
  "area": "450",
  "areaUnits": "m²",
  "totalFloorArea": "180",
  "buildingSiteCoverage": "120",
  "landUseDescription": "Single Unit excluding bach",
  "localBoard": "Waitematā",
  "propertyCategory": "Residential",
  "legalDescription": "Lot 123 DP 45678"
}
```

All monetary values are strings with two decimal places. The CLI converts them to integers (rounded).

## Property ID

The property ID used by this API is the **ACRateAccountKey** — a numeric string assigned by Auckland Council. This is the same ID:

- Used on the Auckland Council rates search page
- Returned as `property_id` by `rates --address` for an Auckland address
- Returned by the `auckland-bin-schedule` skill's address lookup
- Embedded in the council rates page URL: `.../find-property-rates-valuation/{propertyId}.html`

## Discovery notes

- The `experience.aucklandcouncil.govt.nz` domain hosts Auckland Council's "Experience" platform — the rate-assessment endpoint is part of the same API family used by the bin-collection and property-search widgets
- The endpoint name `rate-assessment` returns the current council valuation snapshot, not historical records
- Some properties may return partial data — rural properties may lack floor area; commercial properties may have different field sets
- The `valuationNumber` may change across revaluation cycles
- Valuation date is not directly exposed by this endpoint; Auckland Council revalues every three years (most recent: 2024)

## Stability and safety

- Treat council valuations as official snapshots, not market value — CVs can differ significantly from market prices
- Annual rates is the total assessment; actual payment may differ due to rebates, targeted rates, or arrears
- Endpoint shapes can change without notice as this is not a formally documented public API
- Do not use for financial, lending, or legal decisions without verified council documentation
- Avoid high-frequency polling; the data changes rarely (annual rates updates, triennial valuations)
- This endpoint covers Auckland Council only
