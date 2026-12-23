# FuelWatch RSS

- Authentication: none
- Last verified: 2026-12-23
[Feed parameters](https://www.fuelwatch.wa.gov.au/tools/rss) map the product
and relative day into one request with Suburb and Surrounding. Product is
selected by the request. The response has no independent product field.
Check both the channel description (date and area) and every item date.
The URL is relative to the day of access, so retain the dated results.

An empty list returns exit 2 with coverage unknown. Tomorrow before the
publication window returns 5 without a request. Network errors use 4
(blocked or rate limited) or 5 (unavailable). A mismatched or malformed
feed returns 6. Preserve any Retry-After value.
