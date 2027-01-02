# TheColab skills

Community-built skills help AI agents answer questions about New Zealand and Australia, from fuel prices to bus times. Each folder contains instructions and a Python command you can also run yourself.

## Try a skill

Use Python 3.10 or later. These examples need internet access and no API key.

```bash
git clone https://github.com/thecolab-ai/.skills
cd .skills
python3 skills/fuelclock-nz/scripts/cli.py summary
python3 skills/nz-news/scripts/cli.py headlines
python3 skills/brisbane-bin-days/scripts/cli.py --suburb Toowong
python3 skills/au-abc-news/scripts/cli.py --json
```

Check the skill’s `SKILL.md` for dependencies, access requirements and limits. Some sites support an [optional read-only browser mode](docs/browser-assisted-skills.md).

## Install a pack

Choose [a pack](docs/packs.md) and your agent’s skills directory. Preview the files before copying them.

```bash
python3 scripts/install_pack.py nz-public-data --target "$HOME/.claude/skills" --dry-run
python3 scripts/install_pack.py nz-public-data --target "$HOME/.claude/skills"
```

Use `au-public-data` for Australia. The public packs are read-only. Commercial sites, personal data, paid services and tools that write files have separate packs. The legacy `nz-skills` plugin includes all packs.

## Browse

[Browse by region](docs/browse/index.md#regions) · [Machine-readable catalogue](skills.json)

Browse **1,956 skills**. Skills covering both countries count in both columns.

| Category | [New Zealand](docs/browse/nz.md) | [Australia](docs/browse/au.md) | [Global](docs/browse/global.md) | Total |
|---|---:|---:|---:|---:|
| Transport | [149](docs/browse/nz-transport.md) | [166](docs/browse/au-transport.md) | [4](docs/browse/global-transport.md) | 319 |
| Travel and tourism | [48](docs/browse/nz-travel-and-tourism.md) | [13](docs/browse/au-travel-and-tourism.md) | 0 | 61 |
| Government | [88](docs/browse/nz-government.md) | [81](docs/browse/au-government.md) | 0 | 168 |
| Law and safety | [29](docs/browse/nz-law-and-safety.md) | [49](docs/browse/au-law-and-safety.md) | 0 | 78 |
| Health | [51](docs/browse/nz-health.md) | [45](docs/browse/au-health.md) | 0 | 96 |
| Education | [46](docs/browse/nz-education.md) | [23](docs/browse/au-education.md) | 0 | 69 |
| Community and support | [32](docs/browse/nz-community-and-support.md) | [23](docs/browse/au-community-and-support.md) | 0 | 55 |
| Housing and property | [43](docs/browse/nz-housing-and-property.md) | [35](docs/browse/au-housing-and-property.md) | 0 | 78 |
| Money and business | [85](docs/browse/nz-money-and-business.md) | [79](docs/browse/au-money-and-business.md) | 0 | 164 |
| Jobs | [22](docs/browse/nz-jobs.md) | [17](docs/browse/au-jobs.md) | 0 | 39 |
| Energy, water and telecoms | [56](docs/browse/nz-energy-water-and-telecoms.md) | [61](docs/browse/au-energy-water-and-telecoms.md) | 0 | 116 |
| Environment and weather | [92](docs/browse/nz-environment-and-weather.md) | [72](docs/browse/au-environment-and-weather.md) | [3](docs/browse/global-environment-and-weather.md) | 165 |
| Farming | [19](docs/browse/nz-farming.md) | [24](docs/browse/au-farming.md) | 0 | 43 |
| Shopping and food | [138](docs/browse/nz-shopping-and-food.md) | [119](docs/browse/au-shopping-and-food.md) | [1](docs/browse/global-shopping-and-food.md) | 254 |
| Events, arts and media | [78](docs/browse/nz-events-arts-and-media.md) | [53](docs/browse/au-events-arts-and-media.md) | 0 | 130 |
| Sport and recreation | [69](docs/browse/nz-sport-and-recreation.md) | [54](docs/browse/au-sport-and-recreation.md) | 0 | 116 |
| Tools | 0 | 0 | [5](docs/browse/global-tools.md) | 5 |
| **All skills** | **1,045** | **914** | **13** | **1,956** |

## Access policy

Skills prefer official APIs, feeds, and downloads that respond to public, unauthenticated requests. The shared [`lib/nzfetch.py`](lib/nzfetch.py) helper makes one direct request first and, when a user has configured a proxy, may make a bounded set of retries for blocked responses, rate limits, truncated reads, or recognised challenge pages. Proxy settings are optional secrets loaded from the environment; skills must never commit, print, or include them in errors.

If the bounded attempts cannot retrieve the public resource, the skill must return an explicit blocked or rate-limited outcome rather than an empty success. The repository does not provide CAPTCHA solving, authentication bypass, protected-token forgery, account operation, checkout, booking, payment, or transaction automation. Full contributor guidance is in [CONTRIBUTING.md](CONTRIBUTING.md), and source operators can request removal, attribution, rate changes, or a different supported integration through [COMPLAINTS.md](COMPLAINTS.md).

## For businesses whose APIs we touch

If you operate a service that one of these skills connects to and you'd prefer we didn't, email **adam@thecolab.ai** with the skill name and a brief reason. We action good-faith requests from the affected operator promptly, usually within 5 working days. Full process in [COMPLAINTS.md](COMPLAINTS.md).

But before you do, hear us out on why we built this.

These skills access endpoints that respond to unauthenticated public requests. Requests may use an optional user-configured proxy with bounded retries, as described in the access policy above. We don't bypass authentication, solve CAPTCHAs, forge protected tokens, or operate accounts and transactions. Users of these skills are responsible for complying with the terms of service of the underlying provider. What we've done is make public data legible to AI agents, so a Kiwi using an LLM can actually get useful answers about NZ fuel prices, bus times, pharmacy stock, or property data without us all reinventing the same wrapper a thousand times.

The thing is, agents are going to access this data either way. The only question is whether they do it well, with one clean shared connector, or badly, with ten thousand half-broken scrapers hammering your servers. We think one clean connector is better for everyone, you included.

If you're a business looking at this and thinking "how do we actually want AI agents to interact with our data" rather than "how do we stop them", that's a conversation worth having. We do that work. Email **adam@thecolab.ai** or [open an issue](https://github.com/thecolab-ai/.skills/issues/new) and we'll help you design the right surface: a proper agent-ready API, sensible rate limits, an auth model that fits, the lot. The businesses that figure this out early will own their corner of the agent economy. The ones that don't will get scraped anyway, just less efficiently.

## Contributing

Start with the [contribution guide](CONTRIBUTING.md). Use the scaffold, describe when to use the skill, and label its topic and coverage. Keep the instructions short and put detailed source notes in `references/`. Use Python and prefer its standard library.

Document any API keys, how to get them, free tiers and example environment settings. For websites and feeds, note rate limits, caching and how often the source changes. Run validation, contracts and smoke tests, then regenerate the catalogue before opening a PR.

## Community

Built by the [TheColab](https://thecolab.ai) community, New Zealand's AI builders' collective.

Join us at the next weekly catchup.
