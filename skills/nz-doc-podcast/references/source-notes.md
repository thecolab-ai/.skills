# Source notes

- Primary owner: Department of Conservation
- Primary source: https://feeds.blubrry.com/feeds/doc_sounds_of_science.xml
- Data licence: Copyright DOC Sounds of Science Podcast. See SKILL.md.
- Declared outbound hosts: feeds.blubrry.com,media.blubrry.com,transcripts.blubrry.com,podcastindex.org,www.itunes.com,www.doc.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use the RSS enclosures for listening links. Some historical episode page
links redirect to login. Parse the podcast namespace for episode numbers
and transcript URLs, and the iTunes namespace for durations. Check that the
sequence starts at one, all numbers are present and the newest item matches
the channel publication date. The fixture retains the first episode’s factual
metadata, omits names and trims the description to a topic.

Only feeds.blubrry.com is requested. Other declared hosts identify RSS
namespaces, the publisher and returned media links.
