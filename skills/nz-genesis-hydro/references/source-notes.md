# Genesis Energy scheme monitoring

- Source: https://gesakentico.blob.core.windows.net/genesis/WebGraphs/SummaryTable.xml
- Publisher: Genesis Energy
- Terms: https://www.genesisenergy.co.nz/terms
- Authentication: none
- Last verified: 2026-12-27

One XML GET supplies the public site’s three scheme tables. The last-hour and seven-day columns use the site’s own headings. The rainfall table labels Day7Max as seven-day total and has no peak timestamp. The other tables label it maximum and show Day7DateOfMax. The [Tongariro monitoring page](https://www.genesisenergy.co.nz/about/generation/rivers-lakes-and-rainfall/tongariro-power-scheme) uses expanded station names, including River for R. The [scheme overview](https://www.genesisenergy.co.nz/about/generation/rivers-lakes-and-rainfall) names Lake Takapō/Tekapo. The source does not give a single timestamp for all measurements.

Check the full published group counts (19 Tongariro, 4 Waikaremoana, 2 Tekapo), measurement labels and unique site plus kind within scheme. Explicit turbidity queries also check the Poutu summary in the XML. No unit is stated there. A missing row or unreadable table gives a schema error. Isolated invalid readings are named and counted. A selection without readable matches fails if readings were skipped. Counts cover measurement rows. The feed has no pagination. The fixture trims to a sample of public rows, with smaller expected counts in the offline test.

The Tongariro list spells Okupata Stream as “Okupata Steam”. Both that label and the [individual gauge title](https://www.genesisenergy.co.nz/about/generation/rivers-lakes-and-rainfall/okupata-at-downstream-intake-river-flow) match Okupata Str. at D/S Intake. The result retains the XML spelling. Station identities and group counts are checked even for unreadable values.

Genesis describes a 15-minute update cycle. Age checks allow up to six intervals. Local time inferred from observations against UTC retrieval, with no asserted zone for ambiguous or skipped local clock times. Numbers are reformatted from source decimals including leading-dot fractions.

The storage host returned HTTP 400 for robots.txt, so crawl rules are unknown.
