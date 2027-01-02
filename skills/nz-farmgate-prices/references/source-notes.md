# Source notes

- Primary owner: OECD
- Primary source: https://sdmx.oecd.org/public/rest/data/OECD.TAD.ARP,DSD_AGR_POLIND@DF_MONEVA,/NZL.A.PP..XDC_T?format=csvfilewithlabels
- Data licence: OECD terms allow copying and reuse, including commercial use, with credit. Third-party limits may apply.
- Declared outbound hosts: sdmx.oecd.org
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

One GET returns every commodity and year, about 140 KB of CSV. The address asks for area NZL, yearly figures, measure PP
(producer price, at farm gate), all commodities and unit XDC_T (national currency per tonne). Every row is checked for
those values and for the currency NZD. The dataset is DF_MONEVA 1.3. The version is left blank in the address, so the
current one is served.

On 30 December 2026 there were 11 commodities with a price for each year from 1986 to 2025. A twelfth heading, "Non MPS
commodities", never has a price and is left out.

Each price carries the unit multiplier 6, "Millions", next to the unit "National currency per tonne". Wheat at NZ$502.61
a tonne is a normal price and NZ$502 million is not, so the tag cannot apply. The skill reports the conflict.

Wool is "degreased or carbonized, not carded or combed", so its price is not for greasy wool as shorn.
