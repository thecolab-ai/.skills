---
name: nz-ird-scam-examples
description: "Inland Revenue (IRD) New Zealand scam examples and the numbers it texts and calls from. Use for 'is 5678 really IRD?', 'does IRD text from this number?', 'which phone numbers does IRD call from?' or 'what do fake IRD tax refund emails look like?'. Returns IRD's published list and descriptions only. Does not judge whether a message is real, report scams, or cover other agencies' scams or tax rates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "finance"
  thecolab.source_owner: "Inland Revenue"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.ird.govt.nz/managing-my-tax/scams/latest-scams"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Inland Revenue scam examples and contact numbers

`scripts/cli.py` reads two Inland Revenue pages:
[Latest scams](https://www.ird.govt.nz/managing-my-tax/scams/latest-scams) and
[When we contact you](https://www.ird.govt.nz/managing-my-tax/scams/when-we-phone-you).

```bash
python3 skills/nz-ird-scam-examples/scripts/cli.py numbers
python3 skills/nz-ird-scam-examples/scripts/cli.py numbers --type text
python3 skills/nz-ird-scam-examples/scripts/cli.py numbers --number "+64 4 832 5242" --json
python3 skills/nz-ird-scam-examples/scripts/cli.py examples
python3 skills/nz-ird-scam-examples/scripts/cli.py examples --channel email --search refund --json
```

- `numbers --number` checks one number against both lists in any usual spelling.
  `meta.listed` is true or false. It is left out when part of the list could not
  be read, so do not report "not listed" then.
- **Never turn a match into "this is really IRD".** Numbers can be faked. Never
  turn a miss into "this is a scam" either: the page leaves out IRD's own 0800
  contact lines. Always pass on `meta.note`.
- `examples` gives each example's title, channel and the signs IRD points out.
  Channels are email, text, website, phone and other. `meta.ird_says` holds its
  general points, each list with its opening line. Keep the two together: "We will
  not send you:" changes the meaning of what follows.
- An empty `results` with exit 0 means nothing on the page matched. It does not
  mean the scam is unknown: IRD publishes a few examples, without dates.
- `meta.latest_data` is the day IRD last updated the page (New Zealand date).
  Pass on `meta.warnings`: unread entries (`meta.partial`), or a page more than a
  year old.

Web and email addresses inside scam descriptions are replaced with
`[address removed]`. For how to report a scam, link to
[IRD's page](https://www.ird.govt.nz/managing-my-tax/scams/let-us-know-about-a-scam).
See [source notes](references/source-notes.md) for parsing and errors.

Inland Revenue material is © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Its
[conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
ask for accurate reproduction, acknowledgement and no misleading use. Logos and
pictures are excluded.
