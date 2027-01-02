# Source notes

- Owner: Stats NZ. Licence: CC BY 4.0 unless otherwise stated, https://www.stats.govt.nz/about-us/copyright/
- Primary source: https://www.stats.govt.nz/experimental/business-performance-benchmarker/
- Authentication: none
- Host: www.stats.govt.nz. No key. robots.txt sets `Crawl-delay: 10` and disallows `/admin` and `/Security`
- Page: https://www.stats.govt.nz/experimental/business-performance-benchmarker/ (updated each June)
- Last verified: 2026-12-30

Both file links are read from the page's download block. The year comes from the file title.

| File | Rows checked | Key columns |
|---|---|---|
| Benchmark ratios for all industries: 2025 | 7,296 (228 industries, 8 ratios, 4 bands) | `Industry_ANZSIC_class_code`, `Ratio`, `Value_min_range`, `Value_median`, `Value_max_range`, `Sizeband_name`, `Sizeband_min`, `Sizeband_max` |
| Financial data for all industries: 2025 | 2,898 (483 industries, 6 variables) | `Industry_ANZSIC_class_code`, `Variable`, `Total_YYYY`, `Accuracy_category` |

- Codes are a letter and six digits. Some cover a whole ANZSIC group, for example H440000 Accommodation
- `n/a` appears in 1,185 ratio rows, always in all three values
- `($m)` variables are millions of dollars. Definitions are linked from the page (DataInfo+)
- Any value that is neither a number nor a known marker is returned as `null` with its text, and counted in a warning
- `scripts/statsnz.py` and `scripts/polite.py` are shared with other Stats NZ skills. Keep the copies identical

Fixtures are trimmed rows from the June 2026 files.
