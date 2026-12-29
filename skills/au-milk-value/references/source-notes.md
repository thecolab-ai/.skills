# Source notes

- Primary owner: Australian Dairy Products Federation
- Primary source: https://milkvalue.com.au/australian-dairy-market/milk-values/
- Data licence: Copyright Milk Value Portal. Educational use and guidance only.
- Declared outbound hosts: milkvalue.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The weekly chart loads [its series definitions](https://milkvalue.com.au/wp-content/themes/adpf-mvm/graphs/js/NZ_Aus_CMV.js)
and one [headerless CSV](https://milkvalue.com.au/wp-content/themes/adpf-mvm/graphs/feeds/NZ_Aus_CMV.php).
Read as text only. Verify title, units, feed reference and all four
series names in order before mapping columns. No paging observed.
The fixture uses trimmed chart labels with illustrative values.

Expect Monday labels at midnight and a continuous weekly series.
Reject gaps, duplicate Mondays, future weeks and unverifiable endpoints.
Read each weekly record independently. Skip weeks with nonpositive,
non-finite or missing amounts. An unreadable interior date can be skipped
by row number only when surrounding Mondays confirm the weekly spacing.
Keep the latest listed date even if its values are unreadable. Never
substitute an earlier week. Mark latest data over three weeks old stale. The last date
is a week label, not a publication timestamp. Season benchmarks
change at the July boundary in the observed series. Return both
directly without estimating season dates or recalculating prices.

Milk Value’s robots.txt lists no excluded paths for crawlers.
