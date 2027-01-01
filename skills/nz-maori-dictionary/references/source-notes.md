# Source notes

- Primary owner: John C Moorfield, Te Aka Māori Dictionary
- Primary source: https://maoridictionary.co.nz/
- Data licence: Copyright John C Moorfield, Te Aka Māori Dictionary. No open licence identified.
- Declared outbound hosts: maoridictionary.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public search URL accepts keywords. Each word-def section links to a
numbered /word/ page. Match the title and ID, check the audio marker and
verify the sequence of numbered paragraphs. A new block starts examples
or reference notes even when the previous paragraph has no closing tag.
The initial HTML can end with a loader without a next link. No total or
entry refresh date was observed. Do not infer either from the footer.

Search can include the same numbered definitions without extra word
requests. A damaged entry or repeated ID is omitted and identified on
a mixed page. A failed page check or a page with only damaged entries
remains an error. For names beginning with Te, the optional second GET
after a verified miss follows the spelling pattern of
[entry 10089](https://maoridictionary.co.nz/word/10089).

The fixture trims the structure observed on /word/10062 and replaces
headword, text, ID and audio URL. Copyright information is on
https://maoridictionary.co.nz/dictionary-info and the website footer.

Empty searches exit 0. Bad input exits 2, access refusals 4, network failures 5 and
unverifiable pages 6. No audio, example text or images are downloaded
separately.

The trimmed `empty.html` fixture comes from `/search?keywords=zzqxywvv` on
2026-12-26. The search title, alert and spelling tips appear together.
