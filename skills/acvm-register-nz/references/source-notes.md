# Source notes

- Primary owner: Ministry for Primary Industries
- Primary source: https://eatsafe.nzfsa.govt.nz/web/public/acvm-register
- Declared outbound hosts: eatsafe.nzfsa.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-22

- **Owner:** Ministry for Primary Industries (MPI), New Zealand Food Safety.
- **Register page:** https://eatsafe.nzfsa.govt.nz/web/public/acvm-register. It states "Updated DD-MM-YYYY at HH:MM" and links two CSV files: the entire register and registrations cancelled in the last year. The document IDs are read from the page on every run.
- **Product details:** the page's own search form, sent with the registration number. MPI has no direct link to a product, but label PDFs do have lasting links.
- **Robots:** the host's robots.txt returns 403, so it states no rules. The skill makes two or three small requests per product and caches the 8.6 MB register until the page shows a new update time.
- **Licence:** MPI's copyright page (https://www.mpi.govt.nz/about-this-site/mpi-copyright/) says material is "licensed for use under the Creative Commons Attribution 4.0 New Zealand licence", third-party material excepted. It was read from a 6 December 2026 archive copy, because the live page blocks scripts. Labels are written by the registrant.

## Register file

The file repeats a product for every product type, condition and ingredient: about 59,000 rows for 3,373 products. The skill groups by registration number. Quotes and line breaks inside names are not escaped, so a normal CSV reader misreads the file. `cancelled` was a valid file with no entries on 22 December 2026.

`latest_data` is the page's update stamp in New Zealand time. `registration_date` is the first registration, not the date of the current label. Blank values are returned as null.

## Reading labels

`scripts/pdf_text.py` reads text positions with the Python standard library only. It reports a page as unreadable when it is a scan, outlined artwork, a hidden OCR layer, encrypted or damaged. A passage with characters that have no published Unicode mapping is refused, apart from bullets and the degree sign.

A PDF can hold text that a reader never sees, such as the next panel of the artwork cut off by a clip. A letter counts as visible only if it lies wholly inside the page and every clip, no opaque shape, line or other lettering is painted over it later, and it is not tiny, transparent or the colour of anything that shows behind it. The same letter printed twice in one colour is ordinary bold. A hidden row or column inside a quote becomes a marked gap, and a match that is itself hidden is not quoted.

Light lettering requires a confirmed, contrasting background over the whole letter. The reader can confirm coverage from opaque fills and solid strokes. Dashed strokes, translucent or masked paint, pictures and shadings cannot establish that coverage. A see-through picture, such as MPI's approval stamp, can still obscure earlier lettering if it covers more than a fifth of it.

Text on layers that a viewer hides by default is left out. A page with lines, boxes or comments drawn over it is marked as only partly read, because the mark-up may cross out text. It cannot see words inside pictures. A page whose pictures cover about 0.3 square centimetres or more (room for a few small words; only bullets and hairlines are smaller), leaving out MPI's approval stamp, is listed in `pages_with_pictures` and makes the answer incomplete. The stamp is recognised by how MPI saves it (a see-through picture drawn last, 1,000, 600 or 434 pixels wide, a little taller than wide), checked on 149 labels in December 2026. If MPI changes it, every stamped page is listed: harmless, but update `STAMP_FILES`. It trusts a font's own character map, and does not allow for blend modes or letters drawn wider than the font states.

On 22 December 2026 the reader was compared with Poppler's `pdftotext` on 64 labels, nearly all picked at random. It never produced a number of days, weeks or milkings that the other tool did not find.
