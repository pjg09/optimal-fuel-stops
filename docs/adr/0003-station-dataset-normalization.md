# 0003. Station dataset normalization

- Status: Accepted
- Date: 2026-12-10

## Context

The price list (`fuel-prices-for-be-assessment.csv`) has 8,151 rows and 7 columns: OPIS
Truckstop ID, Truckstop Name, Address, City, State, Rack ID, Retail Price. Profiled on
2026-12-09 (details in [the dataset notes](../dataset.md)):

- 620 rows are in Canada (AB, BC, MB, NB, NS, ON, QC, SK, YT). The brief asks for start and
  finish "within the USA".
- 678 OPIS IDs appear more than once. In all 678 cases every row has the same address, city,
  state and Rack ID, so it is the same physical station. In 597 of them the price differs
  between rows, by up to USD 0.90 (ID 65092). In 227 of them the name differs slightly
  ("PILOT TRAVEL CENTER #1243" and "PILOT #1243"). The file does not explain why.
- Some addresses host several different OPIS IDs (between 271 and 358 depending on how text
  is normalized), for example two chains at the same exit. These are different stations.
- 1,256 City values carry trailing spaces.

## Options considered

1. **Keep every row.** Duplicates the same station in the search and makes the result depend
   on row order.
2. **One station per OPIS ID with the mean price.** Plausible if the rows are readings over
   time, but the file gives no timestamps to support that.
3. **One station per OPIS ID with the lowest price.** Simple and deterministic. Optimistic.
4. **Merge stations that share an address.** Wrong: different IDs at the same exit are
   different businesses with different prices.

## Decision

Exclude Canadian rows. Keep one station per OPIS ID, priced at the lowest Retail Price among
its rows, and named after the row that carries that price (first in file order on ties).
Keep different IDs as different stations even when they share an address. Strip whitespace
from all text fields.

## Consequences

- 6,626 US stations, each with a single deterministic price.
- The lowest price is an optimistic assumption. Total costs may be lower than a driver would
  actually pay at stations with several listed prices. Documented in the README.
- The cause of the repeated prices stays unknown and is stated as such.
