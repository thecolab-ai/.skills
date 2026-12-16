# Reproducing an MBIE supplier comparison

NZ Explained contributed the parser, controls and synthetic examples with AI assistance. The CLI uses TheColab's public-download template and provenance helpers. The contribution draws on a review of historical [MBIE procurement exports](https://www.mbie.govt.nz/cross-government-functions/new-zealand-government-procurement-and-property/open-data) and complements the existing GETS notice reader.

Use the supplier file from the contract award data section. Save each release or archived capture separately. A live link can serve different bytes over time. Acquisition and comparison are separate. The offline command reads the two supplied files. Its `retrieved_at` is the local read time, not the time the publisher first released the data. Preserve source URLs, archive timestamps and the two SHA-256 hashes. No real supplier data is distributed. Check source reuse terms separately.

## Reading the result

- Read CSV as UTF-8 with optional BOM, falling back to Windows-1252. The fallback fails closed (exit 6, naming the file) when the bytes contain UTF-8 sequences that would read as mojibake (Ã, Â, Ä, Å or â€ followed by a continuation character), or when the other file decoded as UTF-8. Each file's `encoding` appears in text and JSON output. Files over 100 MB, devices and FIFOs are refused before parsing. Count CSV records from 1 including the header. A quoted newline stays within one record. Require the seven original headings and one valid report date per file. Invalid inputs return exit 2 or 6 with a JSON error if requested.
- Compare an RFx only when it occurs once on each side. Multi-row IDs need separate review of lots and suppliers. Counts of distinct RFx IDs, profiles and NZBNs have different denominators.
- Names are trimmed and uppercased for comparison. Retain the raw difference count. Exclude empty, NULL, N/A, dash and numeric-looking labels from usable differences. The subset touching N/A or a dash is counted in `placeholder_changes`. A valid-looking label can still be wrong. In detail mode, `other_fields_equal` compares the raw NZBN, address, country and website fields without disclosing them. Even identical fields may all be empty.
- The NZBN screen checks 13 ASCII digits starting with 94 and a GS1 check digit. Never reconstruct lost digits. An unavailable comparison has a null result. Format checks do not prove registration or control. See [GS1 New Zealand](https://www.gs1nz.org/sectors/government/nzbn) and [GS1 specifications](https://ref.gs1.org/standards/genspecs/).
- Group earlier records by the five exact fields from Supplier NZBN through Website. Keep profiles with a usable name, a passing earlier NZBN and at least two distinct single-row RFx IDs. Compare their later names. Classify each group as unchanged, one shared new label, mixed, or unavailable. One missing, multiple or unusable later record makes the whole group unavailable.
- Count an earlier NZBN as comparable only when it has at least two such profiles and all are readable. A contrast requires both an unchanged group and a group sharing one new label. Later names can be compared even when the later NZBN is unusable. Do not infer that an entity changed.
- Check the unchanged group as a counterexample to any claim of uniform replacement. Record what would change your conclusion. Ask for the export key or revision history if the mechanism is unclear.

## Synthetic control

Six invented RFx IDs give two changed names and one changed NZBN among five comparable NZBN pairs. Two old profiles share the same displayed name and number but differ in another field. One profile changes label and the other remains stable. A further record uses scientific notation. Direct summary output omits RFx IDs, supplier numbers and examples. The repository runner may include its input arguments, so omit local paths when sharing logs. Detail output retains RFx locators but omits supplier labels, raw NZBNs, addresses, websites and file paths.

## Verification

- Authentication: none
- Last verified: 2026-12-15
- Scope covered by verification includes synthetic fixtures and archived supplier files. The parser works offline and does not test website availability.
- Health is recorded as `gated`: the repository has no live probe of the MBIE download, and offline fixture checks do not establish source health.

## Why did a supplier change on an old tender?

This offline check is for the New Zealand Government Electronic Tenders Service
(GETS) supplier download. Use it to find a record to reopen, or to ask the
publisher whether editing a profile affects old exports. An award notices CSV
answers a different question. The supplier file must have this header in order.

```csv
RFx ID,Supplier NZBN,Business Name,Full Address,Country,Website,Report Date
```

RFx ID identifies a tender record. The New Zealand Business Number (NZBN)
identifies an entity. Keep both as text. A checksum screens for transcription
problems. It cannot confirm a legal entity or recover digits lost to rounding.

### How to read the example

Open the two CSVs under `tests/fixtures`. Run the example in the skill and
inspect `results[0].counts`. Append `--detail changes` to the command to see
where to look in each source.

| Field | Expected | What to check |
|---|---:|---|
| common_single_ids | 6 | Each RFx ID appears exactly once on both sides. |
| both_pass | 5 | One pair lacks two usable identifiers. Keep it outside the NZBN denominator. |
| label_changes | 2 | Text changed after trimming and uppercasing. This can happen without a change of entity. |
| nzbn_changes | 1 | One of the five comparable number pairs differs. |
| both_changed | 0 | Here the two name changes and the number change occur on separate records. |

If `both_pass` is zero, report the number comparison as unavailable even if
the counter says zero. For an RFx with multiple rows, inspect lots and joint
suppliers before trying to pair them. Repeated comparisons can include the
same record. Summing their counts would overstate the number of unique tenders.

### Follow a difference back to the source

1. Record the report date, capture time, original URL, file hash and CSV record
   numbers on both sides. Same report dates with different bytes need a
   re-publication check. Archive timestamps alone cannot date an edit.
2. Read the original RFx outcome, including later corrections, at
   [GETS](https://www.gets.govt.nz/). Look up complete numbers in the
   [NZBN Register](https://www.nzbn.govt.nz/). Compare the award date with
   the entity's incorporation and name history. Ask about a profile update,
   transfer or correction before concluding the supplier changed.
3. To answer who was paid, obtain a payment ledger or remittance linked to the
   signed contract. When sharing a result, give the two dates, denominator,
   exclusions and an RFx locator. Leave addresses and contact details out.
