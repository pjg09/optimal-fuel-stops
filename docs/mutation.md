# Mutation testing of the optimizer

Coverage says which lines the tests run; mutation testing says whether they would notice a wrong
line. mutmut changes `planner/refuelling.py` one small fault at a time (`<` into `<=`, `-1` into
`+1`, a string into another...) and runs `tests/planner/test_refuelling.py` against each copy. A
mutant is killed when a test fails ([ADR 0019](adr/0019-test-coverage-policy.md)).

Run with `make mutation` (about 90 seconds with 8 processes) or the manual `mutation` workflow.
It never gates a release.

## Result on 2026-12-11

mutmut 3.10.0, Python 3.15.3, 451 mutants:

| Outcome | Mutants |
|---|---|
| Killed by a test | 430 |
| Timed out (the fault makes a loop endless: detected) | 1 |
| Survived | 20 |

All 20 survivors are equivalent: none can change the cost of a plan, which is what the optimizer
minimises, so no test could kill them. Six of them can pick another plan of exactly the same cost
when two costs tie.

| Survivors | Change | Why the result cannot change |
|---|---|---|
| 43, 44, 46, 77, 78 | The sentinel `(inf, -1)`: `-1` into `+1` or `-2`, one more slot in the list | Its cost is infinite, so it never wins a minimum against a real option |
| 124, 125, 132, 133 | `j >= 0` into `j > 0` or `j >= 1` | `j` is always a later station than `i >= 0`, so it is never 0 |
| 59, 62, 69, 72, 144, 146 | `min(..., key=cost)` into a plain `min` of the tuples | The cost is the first item of each tuple, so it decides first; only exact ties go another way |
| 84 | Arrival states for every earlier station, not only those whose full tank reaches this one | The extra states are never reached |
| 114, 118 | The search for the first station beyond the horizon without its upper bound | The horizon never passes the reach of a full tank |
| 140, 141 | The label `"fill"` into another string | Following the plan treats any move that is not "finish" or "empty" as a fill |

The first run, the same day, had 27 survivors: 7 were error messages no test read, one of which
(`None` as a message) would have reached the API as the text "None". The tests now check each
message.
