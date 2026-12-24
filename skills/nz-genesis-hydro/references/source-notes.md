# Genesis Energy scheme monitoring

- Source: https://gesakentico.blob.core.windows.net/genesis/WebGraphs/SummaryTable.xml
- Publisher: Genesis Energy
- Terms: https://www.genesisenergy.co.nz/terms
- Authentication: none
- Last verified: 2026-12-23

One XML GET supplies the public site’s three scheme tables. The last-hour and seven-day columns use the site’s own headings. The rainfall table labels Day7Max as seven-day total and has no peak timestamp. The other tables label it maximum and show Day7DateOfMax. The source does not give a single timestamp for all measurements.

Check the full published group counts (19 Tongariro, 4 Waikaremoana, 2 Tekapo), measurement labels and unique site plus kind within scheme. An inventory change or missing value gives a schema error. Counts cover measurement rows. The feed has no pagination. The fixture trims to a sample of public rows, with smaller expected counts in the offline test.

Genesis describes a 15-minute update cycle. Age checks allow up to six intervals. Local time inferred from observations against UTC retrieval, with no asserted zone for ambiguous or skipped local clock times. Numbers are reformatted from source decimals including leading-dot fractions.

The storage host returned HTTP 400 for robots.txt, so crawl rules are unknown.
