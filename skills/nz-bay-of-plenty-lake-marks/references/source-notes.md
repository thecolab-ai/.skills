# Bay of Plenty maritime layers

- Marks: <https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/MaritimeNavigationalAidAccela/FeatureServer/0>
- Areas: <https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/PersonalWaterCraftAreas/FeatureServer/0>
- Authentication: none. Last verified: 2026-12-30
- Terms: CC BY-ND 4.0 on both items ([marks](https://www.arcgis.com/home/item.html?id=daf47a7d2fc845c78b639ba328e2d056), [areas](https://www.arcgis.com/home/item.html?id=c81ad308d65d4949a6e9bb229bf10188)). Published words and shapes are passed on unchanged. `services1.arcgis.com/robots.txt` answers 403.

On 30 December 2026 there were 919 marks (505 buoys, 323 beacons and 91 poles) and 50 areas (27 water ski access lanes, 15 water ski areas and 8 personal water craft areas). All were read.

- `Icon` holds the useful type (47 values, one record blank). `NavigationalAidType` is only Buoy, Beacon or Pole.
- `Latitude` and `Longitude` are text in degrees and decimal minutes without a sign. All 919 agree with the mapped point to within 20 m. The mapped point is used for searching.
- 113 marks have no description, and longer descriptions are cut off by the source at 100 characters.
- Two Lake Tarawera areas are recorded as "Tarawera", so the word "lake" is ignored in `--location`.
- The areas item says the data was drawn from the 2010 navigation bylaw and updated in 2016.

The fixture holds real mark and area records. The area shapes in it are made-up triangles, because the licence does not allow cut-down copies of the real ones. No personal data.
