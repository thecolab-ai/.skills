# Source notes

- Primary owner: Western Australian Department of Primary Industries and Regional Development
- Primary source: https://www.dpird.wa.gov.au/individuals/recreational-fishing/get-a-recreational-fishing-licence/
- Data licence: State of Western Australia. Commercial reuse requires prior written permission.
- Declared outbound hosts: www.dpird.wa.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Fetch the single HTML page on each call. Check every activity label, AUD price and guide link before filtering. Require the numbered concession conditions, nested alternatives and footnote, multi-activity wording, licence and receipt paragraphs. Skip gear examples. Preserve the licence parts of the customary fishing section only.

The page metadata showed August 2024 when checked. The linked [November 2026 application form](https://www.dpird.wa.gov.au/siteassets/documents/fisheries/recreational/guides-and-infographics/rec_licences_and_fees_application.pdf) agreed with all six base fees at verification. The CLI does not download the form or check for changes there. No update schedule is given. Treat page currency as unknown.

The fixture keeps minimal card structure, factual labels, prices and guide paths. The test supplies synthetic conditions. No form, images or department guidance are bundled. See the [terms of use](https://www.dpird.wa.gov.au/terms-of-use/).
