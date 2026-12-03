# Presentation guide

Every number below was re-derived from the saved data on 30 November 2026
(see `reports/VERIFICATION.md`). If you re-run an experiment, re-check them.

## 1. Research question

Can an LLM, given static-analysis results plus repository context (call graph,
Git history, coverage) retrieved with RAG, prioritise technical debt better
than static analysis alone, and can it produce refactorings that pass a CI gate?

## 2. Setup

- Target: `psf/requests`, frozen at commit `72eccc8d` (23 Dec 2023), the last
  commit before the 1 Jan 2024 cutoff. Context comes from history since 2019-01-01.
- Ground truth: bug-fix commits after the cutoff (2024-01-01 → 2026-10-06). The
  rankers never see this file.
- Static analysis: 500 findings (Pylint 281, Ruff 110, Vulture 56, Radon 53)
  over 235 functions. 84 functions carry at least one debt signal (the candidates).
- 7 of the 84 candidates were bug-fixed after the cutoff; 28 were changed at all.
- RAG: all-MiniLM-L6-v2 embeddings in ChromaDB; 84 queries × 5 neighbours = 420
  neighbours, 0 self-matches.

## 3. Demo order

1. Offline dashboard `reports/requests_dashboard.html` (double-click it, or run
   `./start-demo.ps1`; no server needed).
2. Overview → Method (pipeline diagram) → Priorities (open one function: code,
   metrics, heuristic contributions, RAG neighbours) → Evaluation → Refactoring.
3. Live analysis of any repository: `python run_live.py` → http://127.0.0.1:8600.

## 4. Results: prioritisation

**Baselines on all 84 candidates (7 positives):**

| Method | Precision@10 | ROC-AUC | Spearman ρ vs later changes |
|---|---:|---:|---:|
| Static analysis (composite) | 0.40 | 0.852 | 0.423 |
| Complexity only | 0.40 | 0.843 | 0.520 |
| Context heuristic (no LLM) | 0.30 | 0.896 | 0.412 |
| Context heuristic, no Git history | 0.20 | 0.835 | 0.362 |

**With the LLM: matched comparison on the 72 functions the LLM ranked (5 positives):**

| Method | Precision@10 | ROC-AUC | Spearman ρ vs later changes |
|---|---:|---:|---:|
| Static analysis (composite) | 0.30 | 0.818 | 0.389 |
| Complexity only | 0.30 | 0.810 | 0.504 |
| Context heuristic | 0.30 | **0.913** | 0.414 |
| LLM + RAG (`ollama/smollm2:1.7b`, 3-agent chain) | 0.10 | 0.500 | 0.106 |

- The LLM ranked 72 of 84 functions; 12 failed with invalid JSON.
- An AUC of 0.50 is what a random order scores. The LLM's ρ is significantly
  lower than complexity-only (Δρ −0.398, 95% CI [−0.661, −0.104]) and the context
  heuristic (Δρ −0.309, [−0.567, −0.038]); vs. the static score the difference
  (−0.283, [−0.570, 0.008]) is not significant.
- The no-context LLM ablation has not been run (0/84), so "context helps the LLM"
  cannot be tested yet.
- **Honest answer today:** with this small local model, no. Repository context
  does help, but through the simple heuristic (best AUC 0.913), not the LLM.

**Larger models (30-item Groq pilot, one repeat, exploratory):** without context,
on 23 shared items, GPT-OSS 20B scored AUC 0.925 and GPT-OSS 120B 0.900. With RAG,
120B ranked all 30 items: AUC 0.889, NDCG@10 0.853. The 20B RAG arm hit rate
limits on all 30 calls. Too small to declare a winner, but far above the 1.7B model.

## 5. Results: refactoring

- Gate: separate Git worktree per function; all 593 baseline tests must still
  pass; the function's cyclomatic complexity must drop; Ruff findings and
  duplicated lines must not increase. Up to 2 attempts with failure feedback.
- Baseline target suite: 593 passed, 0 failed, 3 skipped, 1 expected failure.
- Shown run (`ollama/codellama`, 7B): 0 of 5 passed. 4 calls timed out; the 2
  patches that applied broke 176 and 300 tests.
- Earlier run (`ollama/smollm2:1.7b`): 0 of 5 passed. One patch kept all 593 tests
  but did not lower complexity (its target already had complexity 1).
- The pipeline is complete end to end (including `--open-pr` and a GitHub Actions
  workflow); what is missing is a model capable of safe refactorings.

## 6. Limitations to say out loud

- One repository and only 7 (or 5 in the matched set) positive labels: one
  function moves Precision@10 by 0.1; confidence intervals are wide.
- Bug-fix labels come from commit-message keywords; some are wrong (e.g. a
  type-hint change and a comment-only change are counted as fixes).
- No independent expert ratings yet (0 of the 2–3 needed; the 30-function blind
  form is ready in the dashboard's Expert review tab).
- Pretrained models may have seen the public `requests` code.
- The context heuristic uses equal weights; it is a sanity baseline, not a tuned model.

## 7. Next steps

1. Re-run prioritisation with a capable model (e.g. Groq GPT-OSS 120B) for both
   the RAG and no-context arms.
2. Re-run refactoring with `--select-by heuristic --min-complexity 6` and that model.
3. Collect 2–3 independent expert ratings, then `python run_pipeline.py --reports-only`.
