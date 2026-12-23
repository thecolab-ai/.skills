# Source notes

- Primary owner: Queensland Government, Blue Card Services
- Primary source: https://www.qld.gov.au/jobs/blue-card/applications/payment
- Data licence: © The State of Queensland 2026, CC BY 4.0 unless otherwise stated
- Declared outbound hosts: www.qld.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Each command reads one public HTML page. The payment page has one fee table,
a separate effective date, a renewal statement and a list of application fee
exceptions. Preserve explicit “No fee” as text. Fees are reviewed annually.
Warn at 365 days from the fee date, and on either page over a year from its
last update. Reject future dates. No client cache.

The second page is https://www.qld.gov.au/jobs/blue-card/applications/progress.
Its headings separate standard timeframes, delays, risk assessments and combined
applications. Each row represents one topic. Qualifying lists stay attached.
Both pages were trimmed for the fixtures. Neither publishes a row count or a
next page. The CLI ignores payment links, online portals and application forms.
