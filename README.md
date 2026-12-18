# Futoshiki Blitz: Fastest Inequality Grid Solver

[![make.fun · u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989](https://make.fun/badge/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989.svg)](https://make.fun/bounty/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989)
[![rank](https://make.fun/badge/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989/gdd-sys/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989/rank.svg)](https://make.fun/bounty/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989)
[![reward](https://make.fun/badge/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989/gdd-sys/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989/reward.svg)](https://make.fun/bounty/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989)

Fastest-code entry for the make.fun Futoshiki bounty: solve a batch of
4×4–8×8 Futoshiki puzzles (Latin square + inequality clues, unique
solution each) in the least CPU time. `main.py` (Python 3.13, standard
library only) reads `/input/<id>.in` and writes `/output/<id>.out` in
grading, and falls back to stdin → stdout for local runs.

## Algorithm

- **Bitmask domains** — each cell holds a bitmask of candidate values.
- **Longest-chain bounds** — the inequality DAG's longest chain below /
  above each cell seeds its initial domain before search starts.
- **Queue-driven propagation** — only cells whose mask shrank are
  processed; a singleton evicts its value from all row/column peers,
  and every inequality trims the other cell's bound *through empty
  cells* (the larger cell loses everything ≤ the smaller cell's
  minimum, and vice versa), so bounds cascade along chains.
- **Hidden singles** — per-unit (row/column) value counts are maintained
  incrementally on every shrink; a count dropping to 1 queues an
  assignment, a count dropping to 0 is an immediate contradiction.
- **Naked pairs** — when a 2-candidate cell is dequeued and a unit mate
  holds the identical mask, both values are evicted from the rest of
  that unit (event-driven, no per-node unit scans; −24% search nodes on
  the hardest generated puzzles).
- **MRV branching** — branch on the cell with fewest candidates
  (inequality-degree tie-break), copying the flat mask/count lists per
  branch (C-speed list copies beat trail bookkeeping in Python).
- **Fast I/O** — single-digit-aware parsing and bytearray output;
  per-size peer/unit tables are built once and reused across the batch.

## Verification

`python3 tests.py <kit>/examples` checks:

- all 3 official examples **byte-identical** to the reference output,
  and deterministic across repeated runs;
- 300 random puzzles (4×4–6×6; unique, multiple and no solution)
  cross-checked against an independent row-permutation brute force.

## Benchmarks

Measured locally (Python 3.12, in-process, mean of 50 runs):

| case | puzzles | time |
|---|---|---|
| ex1-brief | 1 | 0.07 ms |
| ex2-edges | 9 | 2.98 ms |
| p1-practice | 31 | 14.06 ms |

End-to-end (`python3 -P -s main.py`, median of 30, Python start
included, ≈25 ms of which is interpreter start):

| case | time |
|---|---|
| p1-practice (31 puzzles) | 48.7 ms |
| 20 hardest generated 8×8 (minimal clues) | 75.4 ms |
| 8 hardest generated 8×8 | 56.5 ms |
| 30 generated mixed-size | 48.8 ms |

Generated pool: 310 minimal-clue puzzles (5×5–8×8, many/few/no
inequalities, uniqueness-verified, clues minimized like the hidden
generator) solve in 170 ms total in-process — 0.55 ms/puzzle. Against
plain backtracking (reading order, filled-cell checks only) on
generated 7×7 puzzles the solver is 40–178× faster; hidden-single
propagation alone cuts search nodes ~15× versus singleton+inequality
propagation only (1,921 vs 28,640 nodes on the pool).

## License

MIT — see `LICENSE`.
