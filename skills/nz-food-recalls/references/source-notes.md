# Source notes

- Primary owner: MPI food recalls
- Primary source: https://www.mpi.govt.nz/food-safety-home/food-recalls-and-complaints/
- Declared outbound hosts: www.mpi.govt.nz
- Access mode: bounded first-party portal/index retrieval
- Authentication: none
- Last verified: 2026-12-22
- Update cadence: source-managed active notices
- Reuse: retain primary-source links, published context and Crown/source terms; no republishing claim is made

## Access on 2026-12-22

The host uses Imperva bot protection. It intermittently answers with a 212-byte challenge page and status 200, which
`lib/nzfetch.py` reports as blocked. During this check the list and notices opened from one host while a New Zealand
machine was challenged; research earlier that day was challenged from both. Hence the `gated` health label. Challenges
are never solved or bypassed. No other official source of food recalls was found.

robots.txt allows the recall pages and asks for `Crawl-delay: 10`. A filtered search reads up to 80 notices and does not
wait between them, so prefer `latest`, `recall` or a small `--limit`.

## Feasibility decision

The official yearly index and detail notices were checked directly on 2026-07-19. Search, allergen and brand commands perform a bounded first-party detail enrichment so official batch, hazard/allergen, distribution and consumer-action fields participate in filtering.

The source does not consistently publish an active/closed field. `active` returns exit 7 when the bounded records have no explicit status rather than labelling every historical published notice active.

## Parser and maintenance

Fixtures cover yearly listing, batch/date text, milk-allergen retrieval, distribution and consumer action. Layout changes fail closed with exit code 6.

A detail page counts as a notice only if its canonical address is the notice asked for, its introduction is a dated recall
statement, it identifies the product (an identification table, or a product information section naming what was affected by the recall), and
it gives consumer advice. All 89 notices read on 2026-12-22, from every year since 2016, do. Anything else served with
HTTP 200, such as a maintenance page, exits 6.

Source-owner expectations: bounded, read-only access; no accounts, submission, notification, booking, payment, mutation, private-data enrichment, or automated contact flows.
