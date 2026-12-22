# Source notes

- Primary owner: Medsafe (Ministry of Health)
- Primary source: https://www.medsafe.govt.nz/hot/Recalls/RecallSearch.asp
- Brand lookup: https://www.medsafe.govt.nz/DbSearch/?qry=Product&ingr=NAME and `&brand=NAME`
- Declared outbound hosts: www.medsafe.govt.nz. robots.txt disallows only `/fpdb/`
- Authentication: none
- Last verified: 2026-12-22 (243 medicine recalls, 5,905 in total)
- Update cadence: source-managed
- Reuse: Crown copyright; personal, academic or clinical use with acknowledgement; commercial use needs Medsafe's
  written permission (https://www.medsafe.govt.nz/other/siteinfo.asp)

## Behaviour checked live on 2026-12-22

- The recall form searches brand names only. Its ingredient drop-down had no effect when tested.
- The results heading repeats the search words. The CLI exits 6 if it doesn't, because the form was then ignored.
- One recall ID can be listed under several brand names. The CLI keeps each.
- Some rows have a blank recall action.
- The product search takes `ingr` or `brand` by GET. Both match part of a word, know some synonyms (epinephrine finds
  adrenaline) and return every row on one page with a stated count, which the CLI checks.
- `ingr=codeine` also returns dihydrocodeine. When the words only occur inside a longer ingredient name, that
  ingredient's brands are left out and named in `other_ingredients_excluded`.
- Product names include "(Previously known as: ...)". Those former names are checked too.

## Matching

Names are compared as whole words, ignoring case, accents, trade marks and punctuation. A trailing strength is optional,
so the product "Zantac 150" also matches a recall of "Zantac". A brand can also match inside a longer recall name
("Sample packs of Zantac tablets"); `matched_on.basis` is then `brand_within_notice_name` and deserves a second look.

If the product search fails, matches found by name are returned as partial. With no name match, the command fails.

## Parser and maintenance

Fixtures cover result rows, a legitimate empty result, detail-only identifiers and a trimmed product search. Missing or
changed table structure exits 6. Recall scope is never widened beyond the published fields.

Source-owner expectations: bounded, sequential, read-only access; no accounts, submission, notification, booking,
payment, mutation, private-data enrichment, or automated contact flows.
