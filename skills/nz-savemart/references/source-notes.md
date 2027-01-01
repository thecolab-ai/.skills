# SaveMart NZ

- Source: https://www.savemart.co.nz/locations
- Authentication: none
- Last verified: 2026-12-27

One GET of the all-regions HTML. Extract location-card branch, street and
wysiwyg hours. Retain the optional headline separately. Ignore embedded map
frames. Check literal and expanded addresses before filtering. A missing
schedule still counts when identifying shared addresses or duplicate
branch names. Skip all cards with the same branch name.
Frankton and Whangarei had identical street text on the
verification date. Timaru's headline and detailed days differed. The trimmed
fixture uses substitute examples.
