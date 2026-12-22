# Source notes

- Primary owner: New Zealand Companies Office (MBIE)
- Primary source: https://fsp-app.companiesoffice.govt.nz/orp-master/service/create.html?targetAppCode=orp-master&service=registerItemSearch
- Second source: https://app.businessregisters.govt.nz/sber-master/service/create.html?service=registerItemSearch&dpl_SourceAppCode=sber-incorporatedSocieties&dpl_Advanced=Y
- Data licence: CC BY 4.0 (Companies Office site content)
- Declared outbound hosts: fsp-app.companiesoffice.govt.nz, app.businessregisters.govt.nz
- Access mode: html-readonly, anonymous
- Authentication: none
- Last verified: 2026-12-22

## Page flow

Both registers use one platform. There is no API or stable record link.

1. GET the search page. It redirects to a new "view instance" with its own form address, key and control ids.
2. POST the form with `_CBNAME_=buttonPush`. The answer is the results part of the page, 10 rows.
3. If there are more than 10, POST `pageSizeChange` with option 2 (50 rows), then `selectPage` if needed.
4. POST `invokeMenuCb` with the result's control id to open the record. This needs the cookies the site set in step 1.
5. POST `tabSelect` for Financial Services or Officers.

`lib/nzfetch.py` has no cookie support, so `registers.py` installs a urllib opener with an in-memory cookie jar for the
life of the command. Redirects outside the two hosts are refused. No cookie or key is stored, printed or reused.

## Reading the pages

Fields are read from stable class names: the word after `appAttribute` on records and after `appMinimalAttr` in results
(`RegistrationDate`, `ReregistrationDate`, `LicenseCategory`, `DRSName` and so on). Labels are not used.

The parser stops with exit 6 if the row count differs from "Displaying x-y of n", the record number differs from the one
asked for, the search and the record disagree on status, or a registered provider has no readable services.

## Privacy

The register shows officers' names, roles and start dates on a public tab, and those are returned with `--officers`.
Addresses are reduced to town and postcode because society addresses are often "c/o" an officer's home. Service
addresses, contact details and filed documents are not returned.

## Tests

Fixtures are cut down from real pages for Sharesies Limited and Anderson's Bay Tennis Club. Officer names and the
society's address are made up.
