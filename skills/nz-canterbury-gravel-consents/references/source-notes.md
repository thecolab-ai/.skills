# Canterbury gravel consent sources

- Service: <https://gis.ecan.govt.nz/arcgis/rest/services/Public/Resource_Consents_Active/MapServer>
- Authentication: none. Last verified: 2026-12-30
- Licence: both dataset items ([points](https://www.arcgis.com/home/item.html?id=cd254ba8e830477082078df42b6415fc), [areas](https://www.arcgis.com/home/item.html?id=4514d2124dc44fb3936b0008ebb79795)) say "Creative Commons Attribution 3.0 New Zealand License". `robots.txt` answers 404.

On 30 December 2026 layer 7 held 72 points and layer 41 held 297 areas. All 369 were read, and make 321 sites. ECan says older activities are points, later ones may be areas, and both layers are needed for the whole picture.

- The same site can be in both layers or drawn as several shapes. Records that agree on consent, site, status, dates and volumes become one result, with `mapped_as` and `mapped_shapes`.
- Statuses seen: Issued - Active, Issued - Inactive, Application in Process. Another value is skipped and named.
- Dates are calendar dates stored at midnight, so they are read as written.
- CRC231354 is active and expires on 31 December 2027, but digging was to stop on 21 December 2026.
- CRC173153, CRC163378, CRC233767 and CRC243898 have a stop date before their start date.
- Volumes of 0 and -1 appear on consents that plainly allow gravel to be moved (for example dam and intake works), so both are read as "not entered".
- Neither the fields nor the layer descriptions give a volume unit. What the lifetime figure covers is not explained: for CRC140869 it differs from site to site.
- `LowerSiteDistance` and `UpperSiteDistance` are left out. They have no unit and range from 0.1 to 111,600.
- A site in more than one district or catchment has a comma-separated list, returned as `districts` and `catchments`.
- `HolderName`, `ECNumber` and `Comments` are never requested.

The fixture holds 21 real records with the requested fields. No personal data.
