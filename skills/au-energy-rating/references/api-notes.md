# CKAN actions

Both actions are GET requests under `https://data.gov.au/data/api/3/action/`.

## package_show

Query: `id=559708e5-480e-4f94-8429-c49571e82761`.

A usable body has `success: true` and an object `result` whose `id` is that
package. The organisation title is `result.organization.title`. Licence fields
are `license_id`, `license_title` and `license_url`. The package timestamp is
`metadata_modified`. `resources` is a list. Each resource needs a lowercase
UUID `id`, a non-empty `name`, and boolean `datastore_active`. `format` and
`last_modified` are text or null. `size` is a non-negative integer or null.

## datastore_search

Query: `resource_id` of one active resource from this package, and `limit`
from 1 to 20. An exact model lookup first reads the schema with limit 0.
The model field varies by product. The search sends `filters` as a JSON
object mapping the discovered field name to the requested string.

The response must confirm the resource, limit, filter and first page.
The total must be exact and the records must fit both total and limit.
The field list must identify one known model column and a row id.
Rows with repeated ids, mismatched model values or inconsistent columns
are reported separately. A short page reports the number missing.
No matches returns exit 2. A positive count with no usable rows fails.

Blocked requests and HTTP 429 return exit 4. Other network failures and
timeouts return exit 5. Invalid JSON, schema changes and bodies over
524288 bytes return exit 6. Off-host redirects return exit 7.
