# Source notes

- Primary owner: Frugal Feeds
- Primary source: https://www.frugalfeeds.com.au/category/deals/
- Data licence: Personal non-commercial use under [site terms](https://www.frugalfeeds.com.au/terms-and-conditions/)
- Declared outbound hosts: www.frugalfeeds.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public WordPress [Deals category](https://www.frugalfeeds.com.au/wp-json/wp/v2/categories/10)
has ID 10. Request the most recent 100 category posts in default date order,
using only ID, title, categories, article URL and GMT date fields.
Check descending timestamps and require an older boundary post. Reject
an empty week or a page that cannot cover the full window. The fixture
keeps the public field structure with substitute entries.
