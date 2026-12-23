# SharkSmart WA map feed

- Primary owner: SharkSmart WA, Government of Western Australia
- Primary source: https://www.sharksmart.com.au/shark-activity/
- Data licence: State of Western Australia copyright, https://www.sharksmart.com.au/copyright/
- Declared outbound hosts: www.sharksmart.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The map uses [this JSON feed](https://www.sharksmart.com.au/shark-activity/detection-feed?date_range=02).
The map selector passes date_range 01, 02 or 03 for one, seven or thirty days.
One GET returns all the supplied groups without pagination. robots.txt returned
404 when checked. No operator data is bundled.

Each feed entry is a marker with a list of message and metadata pairs.
The marker timestamp must match the newest item. Read the item's Unix
seconds for feed_time, leaving the published message intact. The summary
counts can refer to animals or detections, so do not sum them.

The service can include older items, including in its 24-hour view.
meta.feed_total counts all items before applying the rolling cutoff.
in_window counts items after the cutoff, returned counts matching reports
and latest_data is the newest item timestamp across the feed before
filtering. retrieved_at is UTC. paging_finished means the single response
was read, with no promise that all sightings were reported or transmitted.
