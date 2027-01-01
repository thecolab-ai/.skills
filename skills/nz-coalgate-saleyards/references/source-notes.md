# Source notes

- Primary owner: Canterbury Central Sale Yards Ltd
- Primary source: https://www.coalgatesaleyards.co.nz/
- Data licence: Site copyright notice, no open licence identified
- Declared outbound hosts: www.coalgatesaleyards.co.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The home page links the featured Post Sales Report separately from older PDFs. The report filename and printed date must agree, with no newer dated report listed. The 28-day warning threshold allows a summer break between weekly sales. It cannot detect a missed week.

The reader expects a single PDF page with a bounded Flate-compressed content stream. It reads positioned literal text or mapped hexadecimal glyphs from the right column, checks the title and sale date, then requires three ordered groups ending before the cattle section. It preserves count headings and reads each labelled price independently within its group. An unreadable size is skipped. Only an explicit N/A and no offering statement (10 November 2026) establish absence of store lambs. Comments are optional introductory prose before the prices, excluding standalone numbers, incomplete sentences, uncertain glyphs and passages containing dollar signs. Image-only PDFs, alternate encodings of prices or layout changes can require a parser update.

The fixture keeps two links, normalized heading and price lines and the split text operators for one range from 17 December 2026. The test constructs a compressed page stream around these fragments. The [10 November report](https://www.coalgatesaleyards.co.nz/files/Post_Sales_Report_10_November_2026.pdf) supplies the trimmed lines in no-store-lambs.txt, including the explicit absence of store lambs.

The saleyard’s robots.txt asks for three seconds between requests, including separate runs.
