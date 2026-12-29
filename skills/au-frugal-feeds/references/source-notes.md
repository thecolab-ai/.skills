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
The _envelope parameter adds WordPress's total and page counts to the reply.
They must agree with the posts received. Check descending timestamps. Require
an older boundary post unless every post fits on the page. A week with no
posts beside older ones is an empty result. A category with no posts at all exits 6,
since a removed category answers the same way. Reject a page that cannot cover the full window. The fixture
keeps the public field structure with substitute entries.
