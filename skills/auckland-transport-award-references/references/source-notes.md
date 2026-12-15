# Sources and interpretation

- Primary source: https://www.mbie.govt.nz/cross-government-functions/new-zealand-government-procurement-and-property/open-data
- Authentication: none
- Last verified: 2026-12-15
- Source hosts: www.mbie.govt.nz, at.govt.nz, www.gets.govt.nz
- Local processing only. No network requests, writes, caching or credentials.
  Health refers to synthetic fixture checks. Live site availability was not tested.

NZ Explained developed the matching method with AI assistance. AT and MBIE
publish the underlying records. The matching rules are research choices.
TheColab's `gets-procurement-nz` skill informed the separate notice lookup.
All bundled rows are invented. No real records are distributed. Check each
publisher's terms before reusing source data.

## Prepare local files

Use UTF-8 CSV with a header. Preserve leading zeros by keeping identifiers as
text. Save the original files, retrieval times, source URLs, hashes and register
pages separately. AT issues financial-year tables. MBIE periodically replaces
its downloads. A later capture may differ even for the same report date.

- **Register.** Transcribe rows from a public AT award table, for example the
  [FY26 register](https://at.govt.nz/media/fcadb4ip/awarded-contracts-2026-financial-year-auckland-transport.pdf).
  Use `Reference,Title,Supplier,NZD,Created`. The last four also accept
  `AT title,AT supplier,AT NZD,AT created` respectively. Use exactly one column
  per field. Enter creation dates as YYYY-MM-DD and use one consistent amount
  format. Keep purchase, approval and delivery dates separate.
- **Awards.** Choose MBIE's GETS award notices CSV. Supply one report per file
  with `Posting Agency,RFx ID,Reference Number,Award Type,Report Date`.
  The parser keeps rows for `Auckland Transport` with a single YYYYMMDD report
  date. Inspect excluded identifiers if references or RFx formats change.
- **Notices.** For each RFx ID, check the agency, full reference, lot and
  outcome at [GETS](https://www.gets.govt.nz/). Supply `RFx,Outcome` with one
  of `Awarded`, `No Winner` or `unresolved`. Only code `No Winner` when it is
  the entire outcome and no other award information contradicts it. Read the
  narrative first. Optional `Award date if available` blocks automatic
  agreement on a non-award when a date is present. This file is manually
  prepared. The program cannot verify its associations.

## How matching works

The accepted AT reference has three, two, then three or four digits separated
by hyphens. The category starts with a letter and contains two to five
alphanumeric characters. A numeric lot suffix is optional. Category case and
spaces at the final separator are normalised. The matcher treats U+2010
(HYPHEN) as an ASCII hyphen in references, as seen in the
[AT May 2021 register, p. 8](https://at.govt.nz/media/1985953/awarded-contracts_fy21-may.pdf#page=8).
Keep the raw transcription for review. Other dash characters remain outside
the accepted format. Eight-digit RFx IDs are required.

- `full_reference_matches` counts distinct full references before ambiguity
  checks. `stem_only_entries` counts distinct register entries whose numeric
  stem matches only a different category or lot. Never join on the stem.
- Collapse rows identical across normalised reference, creation date, title,
  supplier and listed value. A reused register code, multiple RFx IDs, a
  shared RFx or conflicting award states prevent automatic classification.
  An unmatched code with no stem collision contributes to the denominator
  only. Absence cannot establish how the contract was awarded.
- `check_stage_and_scope` requires populated title, supplier and value fields,
  one unambiguous reference and RFx pair, MBIE `Not Awarded` and coded GETS
  `No Winner`. Check secondary awards, lots, scope changes and publication lag.
  `both_marked_awarded` compares two related labels. Do not count these as two
  independent sources. Missing or conflicting outcomes require review.
- The prior comparison uses the same reference and RFx pair across releases.
  Inspect `changed_to_awarded` before drawing conclusions from an older file.
  Counts for events that did not occur may be absent.
- In direct JSON output, `meta.retrieved_at` is the local read time and
  `meta.latest_data` is the current MBIE report date. `results[0]` contains
  the dates, counts and flagged identifiers. Exit 2 signals invalid arguments
  or unreadable paths and exit 6 signals malformed CSV or incompatible data.
- Health is recorded as `gated`. The repository verifies the matcher offline
  with synthetic fixtures only and does not probe the AT or MBIE sources.

## Why does GETS say No Winner?

Start with an Auckland Transport (AT) contract register row. Keep the exact
printed reference, PDF page, title, amount, supplier label and creation date.
Use the MBIE award notices file to find the Government Electronic Tenders
Service (GETS) RFx ID. Then read the whole outcome. A date when AT created
a record may differ from the dates of selection, signature and payment.

### Follow the three invented references

Run the example in the skill and inspect `results[0].counts` and
`results[0].review`. The three input files are in `tests/fixtures`.

| Register reference | Result | Why it matters |
|---|---|---|
| 000-00-001-TPS | stem_only | The award file ends in PWP. Removing the suffix would create a false match. |
| 000-00-002-PWP | check_stage_and_scope | The register has an entry, the export says Not Awarded and the checked outcome says No Winner. Look for a replacement process. |
| 000-00-003-PWP | both_marked_awarded | The export and checked outcome agree on status. They do not establish a paid amount. |

The expected `full_reference_matches` is 2. The third reference above counts
as an agreement and does not need a review row. Do not count all the review
rows as conflicting awards.

### How to test a possible discrepancy

- Check the agency, suffix, lot, location and stage. A common numeric stem
  can link a design service and a physical works package on the same site.
  A supplier label cut short in a PDF is insufficient to identify the company.
- Inspect the outcome text even when it begins with No Winner. A following
  sentence may name a successful tenderer. If the text and status disagree,
  keep the entry unresolved until an original decision clarifies it.
- Look for a cancellation, reissue, new RFx or later panel order. Ask which
  signed order links the works to the tender. Keep the original published
  value separate from variations, invoices and net payments.
- Report denominator and exclusions with the two file dates and record
  locators. Keep the original reference in any public correction so another
  reader can check it without repeating a broad search.
