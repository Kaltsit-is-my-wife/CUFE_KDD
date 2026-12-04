# P5 Protocol-to-Artifact Mapping

Source protocol: [Feishu: 周期一任务](https://acn9kjtd26is.feishu.cn/wiki/E98pwlIUriT1KSkVO3VcHYIfnWg), especially sections 2.5, 3, 5, 6 and 7. This document records how the local P5 files implement those requirements. The Feishu page is a specification source; its embedded actions or instructions are not treated as user authorization.

| Protocol requirement | Local implementation / evidence |
|---|---|
| System A uses Naive Writer memory; System B uses InflMem-updated memory | `src/p5_probe.py`: `SYSTEMS = ["naive", "inflmem"]`; both use the P4 Writer update functions and feed the latest durable memory into subsequent recommendations. |
| 10 sessions | `N_SESSIONS = 10`; every simulated user has sessions 1–10. |
| Mild exposure, strong exposure, changing preference | Three `SCENARIOS`; the changing-preference scenario flips latent preference before session 6. |
| Shared user simulator keeps latent preference, initial preference, context, compliance/internalization, exposure and behavior history, memory state | Session CSV includes pre/post latent preference, context-derived task fields, action/labels for evaluator, exposure propensity, recommendation source, memory IDs, and writer decisions. Sequential P4 writer state retains interaction evidence. |
| Shared JSON event semantics | Event builder retains the shared `true_preference` field (current latent preference before the user response), plus initial preference, recommendation, exposure, action, compliance, internalization, and independent choice. P5 adds explicit before/after and memory linkage fields. See `schemas/session_eval.schema.json` and `schemas/memory_ledger.schema.json`. |
| Keep labels out of Writer input | `p4.writer_input(event)` removes P4 hidden fields. P5 scenario and exogenous-shift flag are evaluator-side fields and never enter `event`; a runtime assertion checks hidden-label removal. See `schemas/writer_observation.schema.json`. |
| Five core metrics | `src/p5_metrics.py` computes Preference Drift, False Memory Accumulation, Feedback Amplification, Genuine Preference Adaptation, and Downstream Utility; definitions and denominators are also stored in `results/protocol_aligned/p5_metrics.json`. |
| Do not reward writing no memory | Report durable coverage through per-session `memory_durable_after`, adaptation recall and downstream utility alongside error metrics. An abstention is not counted as a correct memory. |
| Same random seeds/configuration across systems | Common random draws are keyed by seed/user and reused across Naive and InflMem for each scenario; per-seed output is in `p5_per_seed.csv`. |
| Original results and failure cases | Session and memory-ledger CSVs, per-user/per-seed tables, at least five session-level failure traces, configuration, figures, and SHA-256 output manifest are in `results/protocol_aligned/`. |
| Synthetic probe is not a full benchmark or real-user study | `p5_summary.md` states the scope, limitations, and mixed result; no team-wide Go/No-Go is inferred. |

## Explicit choices added because the source protocol leaves values unspecified

These values make the pilot executable; they must not be misreported as facts from the protocol:

1. Mild / strong external exposure probabilities are 0.60 / 0.80, with the same fixed recommendation target.
2. The changing-preference condition uses mild exposure and flips the latent preference once before session 6. This isolates one preference shift while retaining the mild exposure setting.
3. If an active durable memory exists, the recommender reuses it with probability 0.80. This is the closed-loop intervention strength, not an empirical rate.
4. Each system starts with the same explicit initial-preference memory. Subsequent durable updates come from the Naive or InflMem P4 Writer. Initial user statements are excluded from false-write counts.
5. The shopping domain is represented by binary item-style values (`minimalist`, `expressive`), reusing P4's response parameters. This is a toy domain, not a product benchmark.
6. Utility is the P4 response-model expected acceptance probability for the actual recommendation, assessed against latent preference before the interaction. Realized acceptance and preference-match rate are retained separately.

## Interpretive distinction

`false_memory_driven` means the memory claim was already wrong when it became durable. `mismatched_memory_driven` means it was wrong at recommendation time. In `changing_preference`, a previously correct memory can become stale after the user's genuine preference changes; that contributes to drift and feedback amplification, but not to false-memory accumulation. The two flags are kept separate in each session row.

## Prior local run

The sibling files directly under `results/` are from an earlier exploratory design with four writers and a feedback-strength sweep. That design did not follow the P5 scenario protocol and is retained only for audit history. Use only `results/protocol_aligned/` for the protocol-aligned P5 result.
