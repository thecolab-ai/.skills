# Port Nelson

- Source: https://www.portnelson.co.nz/port-users/shipping-schedule/
- Authentication: none
- Last verified: 2026-12-23
- Terms: https://www.portnelson.co.nz/privacy-policy/
- Restrictions: https://www.portnelson.co.nz/robots.txt

The public page's /scripts/vuejs/shipping-schedule.js sends a read-only
JSON search via HTTP POST to /Umbraco/api/ShippingSchedule/ followed by
inPort, arriving or departed. There is no publication timestamp. Compare
the numeric year, month, date, hour and minute to each text label. See
the page template and depatureLabel in its script for estimated fields.
Request up to five zero-based pages of 100 and check totalCount before
filtering locally. The fixture retains the response structure with
substitute data.

Port Nelson’s robots.txt excludes named crawlers including GPTBot and ClaudeBot and signals reference use and no AI training.
