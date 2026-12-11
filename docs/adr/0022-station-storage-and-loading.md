# 0022. Station storage and loading

- Status: Accepted
- Date: 2026-12-10

## Context

[0003](0003-station-dataset-normalization.md) fixes how the price list becomes 6,626 stations.
[0010](0010-in-memory-spatial-filtering.md) keeps them in NumPy arrays at request time, and
[0015](0015-persistence-and-runtime.md) says `docker compose up` "loads the committed station
data". None of them says where the stations are stored, when the normalization runs, or what
happens when the file is malformed.

Facts checked on 2026-12-10 against the committed file: no byte order mark, no empty field in
any column, every OPIS ID is numeric (largest 73131), prices have up to 8 decimals, and no ID
has rows with different addresses, cities or states.

## Options considered

1. **No table.** Every server worker reads and normalizes the CSV into arrays at startup. No
   import step and no second copy. No database constraints guard the data, every worker repeats
   the work, and stations have no Django model to query or show.
2. **A table rebuilt by a management command on every start.** The command normalizes the CSV
   and replaces the whole table in one transaction. The database checks the data, and the arrays
   of 0010 are built from the table. Costs a second copy of the data (table and arrays) and one
   command at startup.
3. **A table filled by a data migration or a fixture.** Every change to the data needs a new
   migration, or a generated fixture committed next to the CSV: a second committed copy of the
   same data.
4. **Option 2, but only when the table is empty.** Faster restarts, but a changed price list or
   location file would not reach a database that already has stations, and nothing would say so.

## Decision

Option 2.

- **Model.** `stations.Station`: `opis_id` as primary key, `name`, `address`, `city`, `state`,
  and `price` as `DecimalField(max_digits=10, decimal_places=8)`, so every decimal of the file
  is kept exactly. A check constraint rejects prices that are not positive. `Rack ID` is not
  stored: nothing uses it.
- **Normalization in plain Python.** `stations/normalization.py` has no Django imports and
  belongs to the 100% branch coverage core of [0019](0019-test-coverage-policy.md), because it
  decides the price of every station.
- **Loading.** `docker/entrypoint.sh` runs `import_stations` after `migrate`, before gunicorn
  starts. The command deletes and recreates every row inside one transaction, so running it
  again is safe and a failure keeps the previous rows.
- **Loud failures.** Any row that does not have the expected shape (wrong number of fields,
  empty name, address or city, a state outside the contiguous US and Canada, a non-numeric ID,
  a price that is not a positive number, an ID with two different addresses) stops the import
  with its line number. The entrypoint stops on the error, so the server never starts with half
  a price list.

## Consequences

- One validated source of stations, with database constraints, for the arrays of 0010 and for
  any endpoint that shows stations.
- Measured on 2026-12-10: the import takes about 1.15 s, and `manage.py check` alone takes
  1.12 s, so almost all of it is Django starting up.
- Two copies of the data at request time (table and arrays). Both come from the same command
  on every start, so they cannot drift apart.
- Pending: the coordinates and `location_precision` of [0004](0004-tiered-station-geolocation.md)
  join this table when the geolocation output exists.
