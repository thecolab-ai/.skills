# Batch 4 Skills Audit (`nz-ai-policy` .. `nz-recycling-locator`)

Audited 33 skills on 2026-12-14/15 against `origin/main` (`bb827de`).
Baseline live smoke run: 20 pass, 13 gated, 0 fail (`scripts/run_contract_tests.py`: 33 pass, 0 fail).
Shipped 8 focused PRs (at the 8-PR cap); remaining warranted improvements are listed below.

## Verdicts (33 skills)

| Skill | Smoke Baseline | Verdict | Summary |
|---|---|---|---|
| `nz-ai-policy` | pass | problem found, not fixed (8-PR cap) | `fetch_source()` pre-slices HTML before stripping scripts/nav (leaking nav/JS into `preview`), `snippets()` has unconditional `break` capping 1 hit/term, `command_fetch` exits 0 on errors, omits `allowed_hosts`, no parser fixtures. |
| `nz-airports` | gated -> pass | **improved in PR (#342)** | Added keyless public live smoke probes (CHC/WLG/AKL ADS-B, flipping gated->pass), failed closed on ADS-B errors, skipped unconfigured AKL in default multi-airport queries, accepted lowercase `--airport`, added WLG/CHC/ZQN fixtures. (ZQN returned transient HTTP 400 briefly, then 200 on both thebeast and omarchy.) |
| `nz-angel-investment` | pass | problem found, not fixed (8-PR cap) | `ycf get` human output prints `0 record(s)` and drops all fields/metrics; `infer_period()` maps Autumn YYYY to YYYY instead of YYYY-1; `emit_error` writes JSON to stdout for code 1 vs stderr for code 2; omits `allowed_hosts`; no HTML/REST fixtures. |
| `nz-arcgis` | pass | problem found, not fixed (8-PR cap) | `robots.txt`-disallowed `tiledimageservices1.arcgis.com` refusal only runs in `describe` (still crawled by `services`/`search`/`layers`); `query_layer()` OID lookup is case-sensitive on `--format json`. |
| `nz-buses` | gated (API key) | problem found, not fixed (8-PR cap) | `SKILL.md` documents `stops --query` but CLI takes positional `query`; `stops <query> --near <stop>` breaks because `query` filters before `--near` resolution; `as_list()` silently returns `[]` on schema drift; `wheelchair_accessible=False` coerced to `None`; missing `METLINK_API_KEY` exits 1 instead of 3. |
| `nz-case-law` | gated (timeout) -> pass | **improved in PR (#364)** | Narrowed access-challenge check so judgment prose mentioning "access denied" is not rejected; bounded `field(label)` and `case__summary` extraction against cross-field/sibling bleed; unescaped PDF href; rejected blank queries; stopped detail loop immediately on `RateLimited`/`Blocked`. |
| `nz-cinemas` | pass | problem found, not fixed (8-PR cap) | Default multi-chain commands exit 0 with empty results when all 4 chains fail; Event/Rialto HTML drift silently returns `[]`; uncaught `ValueError`/`AttributeError` on malformed upstream fields; punctuation-only filters match everything; redundant Reading token fetch per cinema; weak fixtures. |
| `nz-comcom` | pass | problem found, not fixed (8-PR cap) | `page --json` ignores `--limit`; `--limit 0` returns 1 card and `--limit -1` slices `[:-1]`; `parse_cards` fixed 2000-char slice bleeds/truncates; unescaped `&amp;` in URLs; `.pdf?v=2` missed by `$` anchor; silent `[]` on HTML drift; omits `allowed_hosts`; no `parse_detail` fixture. |
| `nz-consultations` | gated on thebeast / pass on omarchy | problem found, not fixed (8-PR cap) | Live listing passes on omarchy (thebeast IP blocked); real code bugs remain: `_ConsultationParser` increments `depth` on HTML void tags (`<br>`, `<img>`, `<hr>`), dropping subsequent consultations; `parse_date_range()` fails on cross-year ranges (`"15 Dec 2025 to 31 Jan 2026"`); validates `--limit`/`--days` after live HTTP fetch. |
| `nz-council` | gated on thebeast / pass on omarchy | problem found, not fixed (8-PR cap) | Eventfinda `events` passes live on omarchy (thebeast IP blocked), though `test_events` still lacks WAF skip handling for CI/blocked IPs; `--browser` is a silent no-op on `events`/`event`/several councils; `pool <name>` dies if Dunedin (`dud`) is down; `whg` omits `--limit`; `portal.aucklandleisure.co.nz` missing from `allowed_domains`. |
| `nz-data-catalogue` | pass | problem found, not fixed (8-PR cap) | Bundled `catalogue.json.gz` is current (Oct 2026 v4), but `references/skill-map.json` still marks 5 already-shipped skills (`akl-rainfall`, `gtfs-nz`, `nz-ogc-records`, `nz-recycling-locator`, `nz-stac`) as `"status": "planned"`. |
| `nz-electricity` | gated (demand timeout) | problem found, not fixed (8-PR cap) | `demand` sends `_rsdr=Y6` and times out at 30s in smoke (no timeout skip); `cmd_demand` defaults `--from`/`--to` to UTC date (yesterday on NZ mornings); `fetch_powerco_outages` ignores `include_all`; `fetch_unison_outages` skips `"recent"` even with `--all`; `cmd_outages` and `cmd_prices` exit 0 when all upstreams fail. |
| `nz-emergency-alerts` | pass | **improved in PR (#353)** | Supported CAP 1.2 info-less `Cancel`/`Ack` messages (preventing whole-feed crash), fixed UTC chronological sorting in `active_alerts()`, scoped `region` matching to area descriptions/geocodes (not JSON keys), and clamped `point_in_circle` haversine input/radius. |
| `nz-family-support` | pass | problem found, not fixed (8-PR cap) | `verify` uses raw `urllib` `HEAD` without `nzfetch` or `GET` fallback (fragile on WAF 403/405); unvalidated `--limit <= 0` (`verify --limit 0` exits 0); inverted exit codes (2 for upstream, 1 for invalid input); `score_source` leaves punctuation attached to tokens. |
| `nz-ferries` | pass | problem found, not fixed (8-PR cap) | `alerts` without `--operator` crashes (exit 3) when `AT_API_KEY` is unset instead of returning public SeaLink/Interislander/Bluebridge alerts; `sailings auckland-waiheke` silently drops Fullers360; hardcoded AT GTFS `route_id`/`stop_id` hashes go stale silently; `parse_period_ranges` fails on en-dash; no HTML/GTFS fixtures. |
| `nz-food-recalls` | gated (timeout) -> pass | problem found, not fixed (8-PR cap) | `clean()` unescapes HTML before stripping tags and never strips `<script>`/`<style>`; `_sections()`/`parse_list()` leak footer/JS into last section/oldest year; `brand`/`search` match against `json.dumps(row)` (JSON keys); `recall` accepts `..`; SKILL.md says human output default but CLI outputs JSON. |
| `nz-gazette` | gated on thebeast / pass on omarchy | problem found, not fixed (8-PR cap) | Live search passes on omarchy (thebeast IP blocked); real code bugs remain: `parse_notice` non-greedy `.*?</div>` truncates notice body at first nested `<div>`; silent `published_on: null` on date drift; weak `notice` ID validation allows `?`/`#`/`..`; unpaginated `--limit 100`. |
| `nz-grants` | gated (404+WAF) -> pass on omarchy | **improved in PR (#338)** | Fixed `nzfetch` `expect_json` bug breaking all HTML fetches, replaced dead HTTP 404 `/funds/` and `/funds/<slug>/` URLs (confirmed 404 on omarchy too) with live CommunityMatters root/slug URLs (PR #338 passes BOTH `live class4` 22,160 rows and `live funds` on omarchy), fixed `LinkTextParser` bugs, failed closed on drifted HTML, validated `--period` before CSV download, added `live` smoke labels & fixtures. |
| `nz-hansard` | gated on thebeast / pass on omarchy | problem found, not fixed (8-PR cap) | Live Hansard transcript passes on omarchy (`curl/8.7.1` gets SSR HTML; thebeast IP was Radware-blocked); real code bugs remain: Radware redirect to `validate.perfdrive.com` exits 5 (`source_unavailable`) instead of 4 (`blocked`), `_Blocks.handle_endtag` prematurely closes headings on nested `</span>`, and `transcript_status` scans spoken text for `"provisional"`/`"correction"`. |
| `nz-healthpoint` | pass | problem found, not fixed (8-PR cap) | `cmd_search` drops `--open-saturday`/`--open-sunday`/`--open-weekends` unless another branch flag is set; `has_emergency_department` scans whole raw HTML; `extract_description`/`address`/`fees` truncate at nested `</div>`; `time_ranges_from_text` misses `"Open 24 hours"`; `enrich_open_late` catches `SystemExit` in a loop; omits `allowed_hosts`; weak fixtures. |
| `nz-libraries` | pass | problem found, not fixed (8-PR cap) | `cmd_branches`, `cmd_search`, and `cmd_branch` swallow `SkillError` and exit 0 with empty results on total outage; `nzfetch.fetch_text` disables JSON challenge detection for Vega API; Kotui detail uses raw `urllib` with unbounded read; cross-row regex leaks in Sirsi/WCL/Auckland parsers; weak fixtures. |
| `nz-local-government-data` | gated -> pass | **improved in PR (#372)** | Labelled live DIA/MCERT workbook smoke checks with `live` (flipping gated->pass), made `cmd_downloads` fail closed on fetch error, fixed `cmd_local_authority_stats` preview-loop metadata corruption, enabled `expect_json=True` + JSON error wrapping in `ckan_get`, added `--limit`/`--timeout` validation and hyphen-tolerant metric alias fallback. |
| `nz-ministers` | gated on thebeast / RSS pass on omarchy (profiles blocked) | problem found, not fixed (8-PR cap) | Keyless `latest` RSS passes live on omarchy (thebeast IP blocked); minister profile pages remain Incapsula-blocked even in headless Chromium on omarchy (see `NEEDS OMARCHY CHROME`). Code bugs: `_strip_tags()` omits `html.unescape()`, `_APPT_ROW_RE` leaks across rows, relative `pdf_url`, `SKILL.md` claims portfolio lookup (no CLI command), `_open()` omits `allowed_hosts`. |
| `nz-mps-electorates` | gated (blocked on both thebeast & omarchy) | **improved in PR (#358)** | Fixed `parse_members()` per-row link extraction so unlinked/multi-link rows no longer shift `source_url` onto the wrong MP, added `"Firstname Surname"` lookup matching, fixed tag-before-unescape in `clean()`, scoped profile email extraction away from header/footer, supported `<dt>/<dd>` published dates and `<h2>`/nested-span headings, and classified Radware redirects as exit 4 (`blocked`). Live page still Radware-blocked even in headless Chromium on omarchy (see `NEEDS OMARCHY CHROME`). |
| `nz-news` | pass | **improved in PR (#348)** | Fixed `within_since_window()` dropping undated items when no `--since` filter is set, added `parsedate_to_datetime` for GMT/UTC RSS dates, replaced manual 6-entity decoder with `html.unescape()`, fixed Atom `rel="alternate"` & attribute-bearing `<item>`/`<entry>` tags, and failed closed when all feeds fail or return non-feed HTML. |
| `nz-ogc-records` | pass | **healthy** | Strong contract/fixture coverage (17 tests across 10 fixtures), clean `nzfetch`/allowlist/error-code/provenance handling, 8 live checks pass (minor: uncaught `TimeoutExpired` on one smoke subprocess; spaceless >300-char `licenseInfo` truncation edge case). |
| `nz-parliament-votes` | pass | **healthy** | Strong deterministic contract suite (13 tests across 4 fixtures), strict `nzfetch`, fail-closed codes (2/4/5/6), live search passes (minor: `smoke_test.py` doesn't catch `TimeoutExpired`; note client-side `search` query filters only the requested page while retaining unfiltered `total_results`). |
| `nz-parliament` | pass | problem found, not fixed (8-PR cap) | `resolve_bill()` silently returns unrelated `found[0]` when `bill_number` doesn't match; empty/drifted API dicts exit 0 with `[]`/all-`None`; non-dict JSON crashes with `AttributeError`; `--limit <= 0` silently clamped; no detail/resolve fixtures; all-skipped smoke prints `[PASS] live smoke assertions completed`. |
| `nz-point-clouds` | pass | problem found, not fixed (8-PR cap) | `cli.py:679` decodes dataset HTML as `latin-1`, causing UTF-8 mojibake on Māori macrons (e.g. `Wānaka`); `parse_dataset_page()` only inspects the first JSON-LD `<script>` tag; `--offset` undocumented in `SKILL.md`; `--format json` without `--json` prints human text. |
| `nz-police-data` | pass | problem found, not fixed (8-PR cap) | `SKILL.md` documents `trend`, `area`, and `demographics` as working commands while `cli.py` rejects all three with exit 7 (`unsupported_operation`) and defaults to raw JSON despite docs saying human output; `unescape(unescape(html))` runs before regex link parsing; Tableau regex doesn't stop at `?`/`>`; smoke only tests hardcoded `definitions` live. |
| `nz-pricewatch` | pass | problem found, not fixed (8-PR cap) | `cmd_history` fetches product page twice; `category_id` forces TVs on `"14 inch laptop"` and phones on `"phone charger"`; `high = offers[-1].get("price")` becomes `None` when any offer lacks price; `filter_history` raises `TypeError` on naive datetimes; `cmd_trending` swallows `SystemExit` to exit 0 with `[]`; no HTML/RSC fixtures. |
| `nz-product-recalls` | pass | **improved in PR (#367)** | Fixed `clean()` tag-before-unescape so `&lt;3 years&gt;` is preserved, preferred `recall__title` over page-header `<h1>`, fixed `date_match` `datetime` capture, balanced nested `<div>` extraction for hazard/remedy, stripped nav chrome before status check, scoped `matches_filter()` to content fields only (no dict-key/`None` matches), and rejected `..` in `recall`. |
| `nz-recycling-locator` | pass | problem found, not fixed (8-PR cap) | Very strong overall (45 unit tests across 22 fixtures, 12 live checks pass), with one real error-classification bug: `get()` catches `nzfetch.FetchError` (exit 5) before `json.JSONDecodeError` (exit 6), misclassifying invalid JSON as transient outage and causing smoke to skip malformed-JSON regressions. |

## PRs Opened (8 / 8 cap)

1. `nz-grants` — https://github.com/thecolab-ai/.skills/pull/338 (`fix/nz-grants-communitymatters-and-html-fetch`)
2. `nz-airports` — https://github.com/thecolab-ai/.skills/pull/342 (`fix/nz-airports-public-live-and-fail-closed`)
3. `nz-news` — https://github.com/thecolab-ai/.skills/pull/348 (`fix/nz-news-search-dates-and-entities`)
4. `nz-emergency-alerts` — https://github.com/thecolab-ai/.skills/pull/353 (`fix/nz-emergency-alerts-cap-cancel-and-sort`)
5. `nz-mps-electorates` — https://github.com/thecolab-ai/.skills/pull/358 (`fix/nz-mps-electorates-parser-and-lookup`)
6. `nz-case-law` — https://github.com/thecolab-ai/.skills/pull/364 (`fix/nz-case-law-parser-and-block-check`)
7. `nz-product-recalls` — https://github.com/thecolab-ai/.skills/pull/367 (`fix/nz-product-recalls-parser-and-search`)
8. `nz-local-government-data` — https://github.com/thecolab-ai/.skills/pull/372 (`fix/nz-local-government-data-live-smoke-and-errors`)

## Top Follow-Up Priorities (Next Wave Beyond 8-PR Cap)

1. `nz-consultations` — void-element parser depth bug (`govt_consultations.py:28,68-76`) + cross-year date range failure (`108-118`).
2. `nz-pricewatch` — `category_id` misrouting (`14 inch laptop`), `high=None` on missing offer price, `filter_history` naive-datetime crash, `cmd_trending` swallowing errors, duplicate product fetch.
3. `nz-council` — Eventfinda WAF smoke skip handling, `pool <name>` Dunedin outage cascade, `whg` `--limit` slicing, `--browser` wiring.
4. `nz-electricity` — `demand` 30s smoke timeout / UTC date bug, Powerco/Unison `--all` filter bugs, `cmd_outages`/`cmd_prices` exit-0 on total failure.
5. `nz-food-recalls` — `clean()` unescape-before-strip & `<script>`/`<style>`, footer leak in `_sections()`/`parse_list()`, `brand`/`search` matching `json.dumps(row)`.
6. `nz-ferries` — `alerts` crashing without `AT_API_KEY` instead of skipping Fullers, Waiheke silently dropping Fullers360, hardcoded GTFS route/stop hashes.
7. `nz-hansard` — Radware redirect classification (exit 4 vs 5) + `_Blocks` nested `</span>` heading truncation + `transcript_status` false positives (confirmed live SSR works on omarchy).
8. `nz-data-catalogue` — update 5 shipped skills in `references/skill-map.json` from `"planned"` to `"existing"`.
9. `nz-recycling-locator` — fix `nzfetch.FetchError("invalid JSON from ...")` caught as code 5 before `json.JSONDecodeError` (code 6).
10. `nz-point-clouds`, `nz-ministers`, `nz-police-data`, `nz-healthpoint`, `nz-libraries`, `nz-parliament`, `nz-ai-policy`, `nz-angel-investment`, `nz-arcgis`, `nz-buses`, `nz-cinemas`, `nz-comcom`, `nz-family-support`, `nz-gazette` — all documented in the table above.

## Omarchy Verification Notes

Retried all 12 skills/endpoints that hit 403/405/429/WAF/400 on `thebeast` from `omarchy`:

- **Passed live on `omarchy` (IP-blocked on `thebeast`, NOT broken upstream)**:
  - `nz-consultations` (`https://www.govt.nz/browse/engaging-with-government/consultations-have-your-say/consultations-listing/`)
  - `nz-council` (`https://www.eventfinda.co.nz/whatson/events/new-zealand`)
  - `nz-gazette` (`https://gazette.govt.nz/home/search?sortField=publish_date&sortOrder=desc`)
  - `nz-grants` Class 4 CSV (`catalogue.data.govt.nz`: 22,160 rows) + PR #338 CommunityMatters `funds` (`https://www.communitymatters.govt.nz/`); unfixed `/funds/` still returned HTTP 404 on `omarchy`
  - `nz-hansard` (`https://hansard.parliament.nz/` live transcript passed with existing `curl/8.7.1` headers)
  - `nz-local-government-data` (`catalogue.data.govt.nz` CKAN `datasets`)
  - `nz-ministers` keyless RSS (`https://www.beehive.govt.nz/rss.xml`)
  - `nz-ogc-records` (`data-govt-nz`: 2,143 matches)
  - `nz-cinemas` (all 4 chains — Event, HOYTS, Reading, Rialto — 36 cinemas, `errors: []`)
  - `nz-ai-policy` (`digital.govt.nz` `digital-ai-framework`: `ok=True`, 4,000 chars)
  - `nz-airports` ZQN (`https://www.queenstownairport.co.nz/api/flights/arrivals`: recovered to HTTP 200 on both `omarchy` and `thebeast`)

## NEEDS OMARCHY CHROME

The following URLs remained blocked on `omarchy` under both plain HTTP and `chromium --headless=new --disable-gpu --dump-dom`:

- `nz-mps-electorates` — `https://www3.parliament.nz/en/mps-and-electorates/members-of-parliament/` (Radware bot-challenge interstitial on HTTP and `<title>Radware Page</title>` in headless Chromium on `omarchy`)
- `nz-ministers` — `https://www.beehive.govt.nz/minister/hon-simeon-brown` (Incapsula bot wall on HTTP and 1,147-byte challenge stub in headless Chromium on `omarchy`; note keyless `https://www.beehive.govt.nz/rss.xml` passes live on `omarchy`)
