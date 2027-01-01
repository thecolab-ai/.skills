# Store locator

- Authentication: none
- Last verified: 2026-12-27

One anonymous GET of https://bntnz.co.nz/store-locator/json returns a
GeoJSON FeatureCollection. Check the whole collection before filtering.
The description is an HTML postal address. Preserve its order, including
repeated city and region names. The phone comes from
`gsl_props_phone_rendered` and regular hours from `open_hours`.
Use only a local `/bnt-` branch page from `Path`. Ignore branch selection
links. No account, branch setting or form use. Withhold duplicate names
and report invalid features by position and name where available.

Match a bare Whanganui against the branch name. Longer address searches
also recognise Wanganui in the locality and region. Allow a complete
four-digit postcode in an address query when the feed drops a leading
zero. Preserve the published address in the result.

The fixture uses trimmed locator markup with illustrative store details.

BNT robots.txt asks for at least 10 seconds between requests, including between runs.

An empty locator FeatureCollection exits 0. An unmatched name in a populated locator still exits 2.

The empty fixture follows the [GeoJSON FeatureCollection definition](https://www.rfc-editor.org/rfc/rfc7946.html#section-3.3). The live locator was populated.
