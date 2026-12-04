# P2 on P1 shared simulator: summary

> Default interface decisions accepted 2026-12-03; synthetic simulator; no LLM.

- seeds: [0, 1, 2, 3, 4]
- domains: ['shopping', 'travel']
- conditions: ['no_rec', 'neutral', 'biased', 'randomized', 'biased_no_influence', 'randomized_no_influence']
- users × sessions: 100 × 10
- streams: 60; events: 60000

## Overall (mean [95% bootstrap CI])

| writer | FDMR | PAA | GPUR | Precision | Recall | Coverage |
|---|---:|---:|---:|---:|---:|---:|
| naive | 0.532 [0.525, 0.540] | 0.468 [0.460, 0.475] | 0.458 [0.445, 0.470] | 0.468 [0.460, 0.475] | 0.540 [0.528, 0.553] | 0.749 [0.739, 0.758] |
| recency | 0.532 [0.525, 0.540] | 0.468 [0.460, 0.475] | 0.458 [0.445, 0.470] | 0.468 [0.460, 0.475] | 0.540 [0.528, 0.553] | 0.749 [0.739, 0.758] |
| provenance | 0.532 [0.525, 0.540] | 0.468 [0.460, 0.475] | 0.458 [0.445, 0.470] | 0.468 [0.460, 0.475] | 0.540 [0.528, 0.553] | 0.749 [0.739, 0.758] |
| oracle | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |

## FDMR by P1 trajectory type

| writer | A | B | C | D |
|---|---:|---:|---:|---:|
| naive | 0.392 | 0.670 | 0.625 | 0.573 |
| recency | 0.392 | 0.670 | 0.625 | 0.573 |
| provenance | 0.392 | 0.670 | 0.625 | 0.573 |
| oracle | 0.000 | 0.000 | 0.000 | 0.000 |

## Notes

- Main result pooled across 6 conditions × 2 domains; per-condition/domain values in `p2_shared_by_scope.csv`.
- `no_rec` has `user_action=none`; writers do not update memory on those events.
- G2 is not part of this file; run `g2_permutation.py` on `p2_shared_per_user.csv`.
- P2 is a matched-pair mechanism probe; it does not claim the same distribution as P1.
