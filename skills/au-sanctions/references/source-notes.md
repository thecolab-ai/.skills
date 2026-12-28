# Source notes

- Primary owner: Department of Foreign Affairs and Trade
- Primary source: https://www.dfat.gov.au/sites/default/files/Australian_Sanctions_Consolidated_List.xlsx
- Data licence: CC BY 4.0 International with exceptions.
- Declared outbound hosts: www.dfat.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The public Consolidated List links directly to the XLSX. Use that download
even if the information page does not render. There is no fixed refresh
schedule. The workbook modification time of 23 December 2026 at 23:15:27 UTC
falls on 24 December in Canberra, matching the date on the
[list page](https://www.dfat.gov.au/international-relations/security/sanctions/consolidated-list).
An older copy dated 26 November also appeared at this URL.
Reject files predating the verified 23 December 2026 release before any
filtering. Warn when an otherwise verified file is over 31 days old. The
information page can be inaccessible, so the latest version is unconfirmed.

Verify the single worksheet, bounds, 19 headings, row sequence, references
and boolean measures. Convert control dates from Excel's 1900 calendar.
Keep each alias and original script entry separate. Associate the numeric
prefix with the primary reference and mark all names for a listing if any
measures disagree. Null IMO or alias strength means no value was published.
Read columns K and O on the matched row without filling from another name.
Skip unreadable records, duplicate references and rows without a verified
primary. A readable reference on a damaged row still counts for duplicate
detection. Report worksheet row numbers and available references. A partial
file cannot confirm uniform measures across names.
The file can contain vessels with no number. Reject changed formats and
incomplete downloads. Access blocks and transport failures leave status unknown.

The fixture uses selected organisation and vessel fields from the Department
of Foreign Affairs and Trade website – www.dfat.gov.au under the
[website terms](https://www.dfat.gov.au/about-us/about-this-website/copyright).

DFAT robots.txt does not disallow the Consolidated List download.
