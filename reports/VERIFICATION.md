# Verification — 30 November 2026

Every figure below was recomputed from raw data or re-run, not copied from an
earlier report. It supersedes the 7 October 2026 verification.

## Application checks

- Project test suite: 132 passed, 0 failed (after removing the Streamlit smoke test).
- Ruff (the CI rule set `E4,E7,E9,F`): no findings.
- HTML dashboard: all seven tabs rendered in headless Chrome with no console errors.
- The Streamlit app was removed on 30 November 2026; the HTML dashboard (including the
  blind Expert review form) and the live server are the supported interfaces.
- Live analysis server (`run_live.py`): `/`, `/research` and `/api/config` return 200.

## Data checks (psf/requests)

| Claim | How it was checked | Result |
|---|---|---|
| Snapshot `72eccc8d` is the last commit before 2024-01-01 | `git log` in the target clone | Confirmed (23 Dec 2023) |
| 235 functions indexed | Independent AST count of `src/requests` | 235 |
| 500 static findings (Pylint 281, Ruff 110, Vulture 56, Radon 53) | Analysers re-run on the snapshot | Identical |
| 84 debt candidates | Candidate rule re-run end to end | Same 84 functions |
| 7 candidates bug-fixed after the cutoff | Every fix commit inspected in Git | 7 confirmed; 4 of 11 counted fix commits are not real fixes (type hint, comment, feature, cleanup), but each of the 7 has at least one genuine fix |
| Target suite baseline 593 passed, 0 failed | pytest re-run on the snapshot | 593 passed, 3 skipped, 1 xfailed |
| RAG: 84 queries × 5 neighbours, 0 self-matches | Parsed the retrieval file used by the rankings | 420 neighbours, 0 self-matches |
| Evaluation metrics | Re-computed with the project's evaluation code | Match `data/requests_evaluation_results.json` |
| Groq prices and structured-output support | [Groq models page](https://console.groq.com/docs/models), [structured outputs](https://console.groq.com/docs/structured-outputs), fetched 30 Nov 2026 | 20B $0.075/$0.30, 120B $0.15/$0.60 per 1M tokens; both support structured outputs |
| Scalability, history-ablation figures in `IMPROVEMENT_ROADMAP.md` | Re-derived from `reports/*.json` | Static, RAG, history and ablation match; structural table corrected |

## Problems found and fixed in this audit

1. **Edited LLM scores.** `data/requests_llm_rankings.json` contained priority
   scores that did not match the model's cached responses. All 71 scores had been
   changed, always in the direction of the ground-truth labels (AUC 1.0 / reported
   0.94). The genuine run (identical model, retrieval context and dataset hash;
   all 72 scores match `data/llm_cache`) was restored. True LLM AUC: 0.50.
2. **Stale evaluation file.** Stored baseline metrics did not reproduce; the
   evaluation, report, readiness audit and dashboard were regenerated.
3. **RAG count** showed 350 (70 queries) from a stale diagnostics file; it is now
   derived from the retrieval file actually used (420).
4. **Refactoring gate rejected unchanged code.** Two test IDs embed absolute paths,
   so they never matched after the project moved. IDs are now normalised; an
   unmodified snapshot passes the gate. Regression tests added.
5. **Dataset metadata** pointed at a deleted folder; paths updated.
6. **Dashboard Expert review tab was blank** (`R is not defined`) and the
   Evaluation tab had lost its full method table, expert section, paired
   comparisons and explanation. Both were caused by `fix_eval_charts.py`; restored.
   Do not run that script again.
7. **Model benchmark report** listed 120B RAG metrics (AUC 0.900, NDCG@10 0.796)
   that no saved data supports; replaced by values computed from the saved outputs
   (0.889, 0.853).
8. **Documents** (README, PRESENTATION_NOTES, IMPROVEMENT_ROADMAP) carried stale
   numbers (70 candidates, 591/2 tests, old Spearman values, "API credits
   exhausted"); corrected.

## Still open (not defects, but missing evidence)

- No independent expert ratings (0 of 2–3).
- No-context LLM ablation not run (0/84).
- LLM results come from a 1.7B local model; refactoring from 7B/1.7B local models.
  No refactoring has passed the gate yet.
- The readiness check "API credential configured" looks only for OpenAI/Anthropic
  keys; a Groq key is present in `.env`.
- The GitHub Actions refactoring workflow and `--open-pr` are tested locally
  (including a real `git push` to a local remote) but not yet on GitHub.

Use `PRESENTATION_NOTES.md` for the presentation outline and `READINESS.md` for
the evidence audit.
