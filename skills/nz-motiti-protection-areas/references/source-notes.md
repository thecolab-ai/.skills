# Motiti Protection Area layers

- [Service](https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/Regional_Coastal_Environment_Plan_Operative/FeatureServer/128): layer 128 holds the three polygons, layer 129 of the same service the 18 reference points, joined on `ProtectionAreaID`
- Authentication: none. Last verified: 2026-12-30
- Licence: the [ArcGIS item](https://www.arcgis.com/home/item.html?id=e0bdc01f33064784a16998f66060206d) says CC BY-ND, commercial use allowed, no adaptations. The council's [website terms](https://www.boprc.govt.nz/website-terms-of-use/) limit web page content to personal, informational and non-commercial use, so the rules page is linked, not copied.
- `services1.arcgis.com/robots.txt` answers 403. Esri's terms rule out systematic harvesting. A command makes a handful of small requests.

The layers name the operative date, 11 August 2021. Both were last edited on 22 April 2026.

Coordinates are copied from the point layer as text and numbers, unchanged. Point numbers are text in the source and arrive out of order (6 before 5 for MPA1), so they are sorted. The service itself converts the NZTM polygons to WGS84 for GeoJSON. The skill does not simplify or redraw them.

Extra names that find an area (Te Papa, Te Porotiti, Motuhaku Island, Motunau Island) come from the council page. The answer always gives the map layer's own name.

The fixture is the full set of attributes for both layers with made-up triangles in place of the polygons. CC BY-ND 4.0, Bay of Plenty Regional Council.
