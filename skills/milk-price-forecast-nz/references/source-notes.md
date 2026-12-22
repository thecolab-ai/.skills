# Source notes

- Primary owner: Fonterra Co-operative Group Limited
- Primary source: `https://www.fonterra.com/nz/en/our-stories/media.html`
- Declared outbound hosts: www.fonterra.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-22

- **Owner:** Fonterra Co-operative Group Limited.
- **Source:** media releases under `www.fonterra.com/nz/en/our-stories/media/`. robots.txt does not block them.
- **Finding releases:** Fonterra's sitemap, plus the five newest releases listed beside each article, because the sitemap can lag by several weeks. `release-dates.json` holds the publication dates of known releases, so old pages are not fetched again to check their dates. It holds no release text.

## Terms

From the website terms and conditions page (`www.fonterra.com/nz/en/terms-and-conditions.html`), read on 22 December 2026:

- "No material from this Site (except for media releases published in the Newsroom) may be reproduced, adapted or distributed, in whole or in part, or on any media without written permission (which includes email) from Fonterra."
- "Unless otherwise stated, you are permitted to copy text published by Fonterra on this Site for your own non-commercial use only".
- "You may not create a link from any other website to any part of this Site, other than the homepage, without our prior express consent".

The first rule confirms that media releases are exempt from the reproduction ban. Nothing says whether commercial reuse is allowed, and nothing mentions automated reading. A person should decide on commercial use and the linking rule.

## Reading the figures

Release wording varies, so `scripts/releases.py` works sentence by sentence:

- It drops figures a sentence moves away from ("from $9.75 to $10.10"), and ignores organic milk, earnings, auction prices and advance rates.
- It returns no midpoint or range if sentences disagree, or if the midpoint falls outside the range.
- It compares each "from" figure with the release before it. A mismatch adds a `CHECK` note.

On 22 December 2026 the figures for all six seasons from 2021/22 to 2026/27 were compared by eye with the release text, and matched. Three releases give a range with no midpoint, so the midpoint is null.
