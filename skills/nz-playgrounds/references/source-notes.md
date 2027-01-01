# Source notes

- Primary owner: Cancer Society and University of Otago Research Collaboration
- Primary source: https://services1.arcgis.com/NIkwK16KnqB4PR1J/arcgis/rest/services/New_Zealand_TA_managed_playgrounds/FeatureServer/0
- Data licence: No licence stated on the ArcGIS layer item
- Declared outbound hosts: services1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-26

The [public explorer](https://www.arcgis.com/home/item.html?id=88308e4d1802425dba7c82008cd28669)
describes the photographic method. Its [playground map](https://www.arcgis.com/home/item.html?id=6c2eb0ea9dc34c9484aed4f51e13e4a4)
uses the listed layer. The explorer filters map play equipment shade to
`PG_shade_cat` and spectator shade to `Supervisor_shade_cat`.
The pop-up supplies the text fields. Retain the source spellings.

The app mentions both January and May 2025 updates. Use the layer's
`editingInfo.dataLastEditDate` (Unix milliseconds) for the file edit
and `Year_photograph_taken` with `Month_photograph_taken` for each record.
Keep source month spellings such as June and Sept. A year in the month column
is invalid. The Yes/No amenity labels use `Public_toilets`, `Drinking_fountain`,
`Picnic_table` and `Seating`. Preserve the separate notes in `Other_amenities`,
`Surface` and `Accessible_equipment`. Some images predate the
edit by years. There is no verified current-condition date.

Read all IDs and fetch the search field in batches of up to 1,800 IDs.
Check each batch against the ID list. Match case, macron, apostrophe and spacing
variants locally, then request full attributes for the selected page. Verify the batch length, IDs, advertised columns and original filter.
Identify unreadable records by missing IDs in a full-length batch. The total
excludes unreadable search entries and includes matches omitted on the detail page. IDs can
change between releases. Rerun a search if the layer date changes.
The fixture trims metadata and a Dunedin search to two records and
replaces equipment and shade prose with nulls. No images are used.

Unknown photo years are null with a warning. Report any omitted records or unreadable fields.

Invalid input, unknown names in populated layers and pages beyond the result exit 2.
Blocked or throttled requests exit 4, network failures 5 and changed or
incomplete responses 6.

The ArcGIS host refused robots.txt with HTTP 403, so its crawler rules are unknown.
