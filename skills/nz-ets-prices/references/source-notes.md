# Source notes

- Maintainer: Theecanmole, a volunteer who publishes NZU price datasets on GitHub
- Licence: ODC Public Domain Dedication and Licence 1.0 ([prices](https://github.com/theecanmole/nzu/blob/master/Licence.txt),
  [trades](https://github.com/theecanmole/emstradepoint-new-zealand-emission-unit-prices/blob/main/Licence.txt))
- Host: raw.githubusercontent.com. It has no robots.txt. GitHub's
  [acceptable use policies](https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies)
  forbid excessive automated bulk activity. Each command makes one request.
- Declared outbound hosts: raw.githubusercontent.com,github.com
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

| Command | File | Contents |
|---|---|---|
| `latest`, `on`, `history` | `nzu/master/spotprices.csv` | 2,343 dated prices from 2010-05-14, irregular dates |
| `monthly` | `nzu/master/nzu-month-price.csv` | 200 monthly means. The 15th in the file is only a month label |
| `trades` | `emstradepoint-…/main/Tradesuniqueall.csv` | 2,493 trades from 2021-02-17 |

- Early spot prices were copied by hand from news reports and broker pages. Recent ones come from emsTradepoint trades.
  The repository's `nzu-edited-raw-prices-data.csv` lists the origin of each price.
- The repository also has "infilled" files with interpolated prices. This skill never reads them.
- `uniquetrades.csv` stopped in November 2025, so `Tradesuniqueall.csv` is used.
- Trade products are `CP-NZU` (spot delivery) and `CP-NZU (F)` (later delivery). Compare them with care.
- The trade timestamps have no stated time zone. Dates in the daily files are plain dates.
- The daily median file can differ from trade timestamps by one day, so it is not offered as a trade date.
- `latest_data` is the newest readable record in the file that answered.

Unreadable rows, prices outside 0 to 1,000 dollars and future dates are left out, counted and named in `skipped`.
A missing column or a file with no readable row exits 6. Fixtures are trimmed copies of the real files.
