---
name: thecolab-brand
description: "Use when creating TheColab.ai branded outputs: decks, proposals, one-pagers, event collateral, social images, reports, or WhatsApp bot responses that need The Colab's voice, positioning, colours, and visual style."
license: MIT
compatibility: "Requires Python 3.10+"
metadata:
  thecolab.country: "global"
  thecolab.region: "none"
  thecolab.category: "tools"
  thecolab.source_owner: "TheColabAI"
  thecolab.source_type: "internal"
  thecolab.auth: "none"
  thecolab.access_mode: "documentation-workflow"
  thecolab.data_class: "internal"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "documentation-workflow"
  thecolab.pack: "thecolab-internal"
  thecolab.source_url: "https://thecolab.ai/"
  thecolab.allowed_domains: "thecolab.ai"
  thecolab.last_verified: "2026-11-29"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# TheColab.ai Brand Skill

Use this with `pptx` whenever a deck, presentation, workshop pack, pitch deck, proposal, event recap, or client-facing visual should look and sound like The Colab.

## Brand Snapshot

The Colab is a New Zealand AI consultancy and community helping businesses move from AI demos to operational capability.

- **Positioning:** practical AI operators, not ivory-tower consultants.
- **Core promise:** model-agnostic AI strategy + implementation that turns pilots into production workflows.
- **Audience:** NZ business leaders, founders, operators, councils, associations, and technical teams.
- **Founders:** Simon Conroy (strategy/commercial) and Adam Holt (technical/agentic systems).
- **Community:** Claude Code Meetups NZ and hands-on AI education/events.

## Voice

- Direct, useful, sharp, warm.
- Confident without corporate theatre.
- Prefer concrete verbs: build, ship, automate, measure, integrate, operate.
- Use light NZ flavour when appropriate; do not overdo slang.
- Avoid generic AI waffle: "unlock potential", "leverage synergies", "future-proof your business", "cutting-edge solutions".

## Message Pillars

1. **AI that works in the business** — not another strategy PDF that dies in SharePoint.
2. **Humans + agents together** — the practical operating model is collaboration, not magic replacement.
3. **Fast pilots, real constraints** — prove value quickly, with privacy, integrations, and workflow ownership considered early.
4. **Model-agnostic by design** — OpenAI, Anthropic, Google, and open-source models are tools, not religions.
5. **Community-backed learning** — meetups, demos, and shared practice keep the work grounded.

## Visual Direction

Use the live `thecolab.ai` website as the brand source of truth. The look is editorial, premium, warm, and sparse — not neon SaaS sludge.

### Site-Derived Palette

Taken from the live thecolab.ai CSS (checked 29 Nov 2026). Use these as defaults unless a client brand overrides them:

- **Warm cream:** `#F4F1EA` — main canvas/background.
- **White card:** `#FFFFFF` — cards and content panels.
- **Slate ink:** `#263341` — main body text.
- **Body slate:** `#465565` — secondary body copy.
- **Heading slate:** `#3B4E62` — headings, the logo wordmark colour family.
- **Colab blue:** `#036DA0` — links, primary buttons, headline emphasis, metric accents.
- **Sky blue:** `#05A5F1` — the ".ai" circle in the logo, high-energy accents.
- **Pale sky:** `#E4F4FD` — soft panels behind accents.
- **Muted:** `#5A6776` — captions/supporting text.
- **Line:** `#E3DED3` — card outlines and rules.
- **Dark panel:** `#1F2B38` — dark community/CTA sections and footers.
- **Verified green:** `#3B6B48` — only ever means "checked/verified".

Recommended balance: 65–75% cream/white, 15–20% slate, 5–10% blue. No orange, no purple, no neon.

### Logo

Always take the logo from the live thecolab.ai header (`https://thecolab.ai/assets/img/logo.png` for light backgrounds, `logo-light-320.png` for dark). It is a stacked serif wordmark, a small "the" above a large "colab" (slate blue on light backgrounds, cream in the light version), with a sky-blue circle holding a white ".ai" at the lower right. Never copy a logo out of an old PDF or deck, and never let an image model draw one from memory: pass the real file in as a reference image, or place the file in code.

### Illustration and Generated Images

The house image style is the one on `thecolab.ai/community/built` (133 project illustrations as of 29 Nov 2026): a **soft matte miniature 3D diorama**, like a premium flocked vinyl collectible.

- Simple rounded chunky forms that read clearly at small sizes; velvety matte surface; no outlines.
- Gentle studio light from the upper left, soft contact shadows, elevated three-quarter view, generous margins.
- Site palette only (cream, slate, Colab blue, sky). Plain cream background unless a scene is described.
- Tactile objects and small scenes that show what the thing really is or does; no invented screenshots.
- No text, no logos drawn by the model, no watermarks, no realistic humans, no Māori motifs or patterns, no neon or purple.

Prompt block to paste into an image request:

```
Style: soft matte miniature 3D diorama, like a premium flocked vinyl collectible. Simple rounded chunky forms that read clearly at small sizes, velvety matte surface, no outlines, gentle studio lighting from the upper left, soft contact shadows, elevated three-quarter view, clean and uncluttered with generous margins. Palette: warm cream #F4F1EA, slate #263341, Colab blue #036DA0, sky #05A5F1 and pale sky #E4F4FD. Plain warm cream background unless a scene is described. No text, no logos, no watermarks, no realistic humans, no cultural motifs, no neon, no purple.
```

For a model that accepts reference images, the best result comes from passing a brand reference strip (the real logo in dark and light versions, palette swatches, and three live site illustrations) alongside the prompt.

### Type & Components

- Headings are an editorial serif: Playfair Display (Georgia / Times-style as fallback), tight tracking.
- Body copy is Inter (system sans as fallback), generous line height.
- Primary CTAs are Colab blue (`#036DA0`) rounded rectangles with white text (hover `#025A85`); the dark secondary button is heading slate `#3B4E62` with cream text.
- Cards are rounded white panels with soft borders/shadows.
- Metrics use big bold sans numerals with blue accents.
- Dark community/event sections use the dark slate panel with cream text and blue accents.

## Deck Rules

When creating HTML→PDF decks, proposals, or presentation-style outputs:

1. Start with the story: audience, decision, one-line takeaway, slide spine.
2. Use the thecolab.ai visual system: warm cream canvas, slate serif headlines, blue emphasis, rounded cards.
3. Every slide should have a visual structure: cards, timeline, callout, process flow, comparison, quote block, or metric panel.
4. Keep text tight: one idea per slide, 3–5 bullets max, no paragraph sludge.
5. Include proof/receipts when making claims: metric, example, source, or operational implication.
6. Treat first-pass decks as editable working drafts unless the user asks for polished final art.

## Layout Motifs

- Website-style hero: centered editorial serif headline with blue emphasis word.
- Cream content slides with rounded white cards and sparse blue accents.
- Slate-to-blue metric panels for headline statistics.
- Before/after columns for transformation stories.
- Three-card operating model: **Discover → Build → Operate**.
- Timeline/process flows for pilots and implementation plans.
- Dark slate community/CTA sections with cream text and blue CTA accent.

## Slide Copy Patterns

Use these phrases as anchors, not mandatory copy:

- "From demo to operating rhythm"
- "Practical AI capability, built with your team"
- "Pilot fast, integrate deliberately"
- "Agents where they help; humans where judgment matters"
- "The model is not the strategy — the workflow is"

## Clawd / Community Mascot

For community and playful outputs, Clawd is a mischievous kea: curious, clever, occasionally chaotic, stealing unattended API tokens and pecking at bad prompts. Use him for warm humour, not for serious enterprise collateral unless the brief invites it.

## Files & Validation

This is a documentation/brand skill. Use `scripts/cli.py palette --json` for machine-readable colours or `scripts/cli.py skill` for the full guide. The `scripts/smoke_test.py` file validates that the brand guidance remains present for CI.
