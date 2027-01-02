# Source notes

- Primary owner: Otago Regional Council
- Primary source: https://www.orc.govt.nz/consents-and-compliance/current-notified-applications
- Data licence: © Otago Regional Council. Personal, informational and not-for-profit use, with a prominent copyright acknowledgement
- Declared outbound hosts: www.orc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages

- The list page holds six sections that fold open, one for each stage. On 30 December 2026 (page updated 3 December) it had none open,
  one with submissions closed, none awaiting or in a hearing, five under decisions and 28 archived.
- Each case links to its own page. Layouts vary: most repeat the public notice (purpose, location, deadline) and list
  files by section. The Shotover wastewater page is a hub that links to further pages.
- `page_url` is `null` when the council's own link is broken. This was so for Criffel Water RM16.093.

## Behaviour

- A stage with no cases is accepted only when its section says "None currently". Otherwise it is named as skipped.
- A new or renamed section keeps its cases with `stage: null` and a note.
- Files are any link to the council's media folder. `published` is the month shown beside the file, if any.
- Files whose section or title mentions submissions or submitters are counted but not listed, apart from blank
  submission forms.

## Southland

Environment Southland answered this machine with empty pages and HTTP 403 on 30 December 2026, so its tables could not be read or
tested. Its terms also need written consent for commercial use. It is left out.
