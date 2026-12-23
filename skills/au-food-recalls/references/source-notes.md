# FSANZ source notes

- Authentication: none
- Last verified: 2026-12-23

The public [Australian food recall alerts](https://www.foodstandards.gov.au/food-recalls/recall-alert)
view supplies the displayed range and total. Page numbers in the URL start at zero.
The CLI checks contiguous ranges, unique links and descending publication dates.
A changing register can still shift records between requests. The index has a
limited history and does not specify a refresh interval.

Recent records have separate summary and recall information sections. Older
records put free text in the summary, sometimes including contact details.
Keep batch codes as text. Never infer a recall's end date from a best-before or
use-by marking. The source supplies no standard time zone for printed product codes.
