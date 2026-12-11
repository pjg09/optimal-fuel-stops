# Fuel price dataset

Notes on `fuel-prices-for-be-assessment.csv`, the price list provided with the brief. All
figures were counted on 2026-12-09 with a script, not estimated.

## Provenance

- **Source.** Provided by Spotter AI with this assessment, received on 2026-12-09.
- **Location.** [`data/fuel-prices-for-be-assessment.csv`](../data/fuel-prices-for-be-assessment.csv),
  committed unmodified. Every cleaning step happens in code ([ADR 0003](adr/0003-station-dataset-normalization.md)),
  never by editing the file.
- **Integrity.** SHA-256 `c704371f141ded9c54df6c32d488a0ba2ceb589f88c936c967daa5330e0cd241`,
  577,081 bytes. Check it with `sha256sum data/fuel-prices-for-be-assessment.csv`.
- **Ownership.** The prices carry OPIS identifiers and belong to their original source. They are
  included only so that this exercise can be built and reviewed. Any data derived from them in
  this repository (for example station coordinates) inherits that condition.

## Shape

- 8,151 rows, 7 columns: `OPIS Truckstop ID`, `Truckstop Name`, `Address`, `City`, `State`,
  `Rack ID`, `Retail Price`.
- Truck stops (Pilot, Love's, TA, Kwik Trip and others).
- Retail Price from USD 2.687 to USD 6.399 per gallon, median USD 3.432.
- Prices have 3 decimals in 5,389 rows and 4 to 8 decimals in the rest (`3.00733333`), which
  suggests some values are averages. The file does not say.
- No coordinates.

## Geography

- 620 rows in Canada: AB, BC, MB, NB, NS, ON, QC, SK, YT.
- 7,531 rows in 48 US states. No rows for Alaska, Hawaii or DC.
- 3,808 distinct (city, state) pairs in the US after trimming whitespace and ignoring case
  (3,813 if case is kept: five cities are written in two ways). Recounted 2026-12-10.
- 1,256 `City` values have trailing spaces.

## Repeated IDs

- 678 OPIS IDs appear more than once (up to 6 rows), 568 of them in the US.
- In all 678, every row has the same address, city, state and Rack ID.
- In 597, the price differs between rows. Largest spread: USD 0.90 (ID 65092).
- In 227, the name differs slightly between rows (`PILOT TRAVEL CENTER #1243`, `PILOT #1243`).
- 9 IDs have rows that are exact copies on all seven columns (26 surplus rows in total).
- 6,626 distinct OPIS IDs remain in the US.

## Shared addresses

Different OPIS IDs at the same address (for example two chains at one exit): 271 addresses
comparing raw text, 331 after trimming whitespace, 358 after also normalizing case and inner
spaces. These are different stations.

## Address formats (US, one row per ID)

| Format | Stations | Share |
|---|---|---|
| Highway plus exit number (`I-44, EXIT 283 & US-69`) | 3,706 | 55.9% |
| Roads joined by `&`, no exit (`US-411 & SR-20`) | 1,176 | 17.7% |
| A single road, or concurrent names of one road (`US-281`, `US-9/SR-9`) | 1,684 | 25.4% |
| Mile marker | 16 | 0.2% |
| Other | 44 | 0.7% |

Classification by the address parser in `stations/geolocation/addresses.py` (counted 2026-12-10).
In the grammar of these addresses, `&` joins two roads that cross, `/` joins two names of the same
road, and `EXIT n` gives the exit number. 2,637 addresses have roads on both sides of `&`, with or
without an exit. The pilot's parser counted 3,703, 1,172, 1,685, 16 and 50, and 2,625 with both
sides: it did not read a dash followed by spaces (`I- 90`) as a road.

Some addresses are wrong: the geolocation pilot found `I-95` listed in Madras, Oregon, and an
`I-81` exit listed in King George, Virginia, far from I-81. See the
[geolocation pilot](geolocation-pilot.md).

How these facts shape the data model: [ADR 0003](adr/0003-station-dataset-normalization.md) and
[ADR 0004](adr/0004-tiered-station-geolocation.md).
