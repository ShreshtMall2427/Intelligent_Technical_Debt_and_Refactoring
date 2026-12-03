# Comprehensive Project Report — Intelligent Technical Debt & Refactoring

## 1. Executive Summary & Research Question

**Intelligent Technical Debt & Refactoring** is an automated, multi-phase software engineering pipeline and research platform designed to detect, contextualise, prioritise, and refactor technical debt in Python repositories.

> **Core Research Question:**  
> *Can an LLM combine static-analysis results with repository context to prioritise technical debt and recommend refactoring more effectively than static analysis alone?*

The system analyses a Python repository at a temporal cutoff (default `2024-01-01` for `psf/requests`), enriches every finding with repository context (call graph, function-level and file-level Git history, test coverage, and docstrings), indexes debt items in a vector database for Retrieval-Augmented Generation (RAG), runs a chain of specialised LLM agents to prioritise and recommend refactorings, evaluates rankings against post-cutoff ground truth, and validates LLM-generated code patches through an automated CI gate.

---

## 2. End-to-End Architecture (6 Phases)

```text
Target Repo @ Cutoff (e.g. psf/requests @ 2024-01-01)
  ├── Phase 1: Static Analysis (Radon, Ruff, Pylint, Vulture, AST Clone Detector)
  ├── Phase 2: Context Enrichment (Call Graph, Function/File Git History, pytest-cov)
  ├── Phase 3: RAG Indexing & Retrieval (ChromaDB + all-MiniLM-L6-v2 embeddings)
  ├── Phase 4: Multi-Agent LLM Chain (Analysis Agent → Priority Agent → Refactor Agent)
  │            └── Optional CrewAI sequential backend + no-context ablation arm
  ├── Phase 5: Evaluation & Reporting (Spearman ρ, Kendall τ, Precision@K, NDCG@10, ROC-AUC)
  │            └── Static HTML Dashboard + Live Analysis Server (run_live.py)
  └── Phase 6: Automated Refactoring & CI Gate (Refactor Code Agent → ai-refactoring/* branches)
               └── Gate: pytest vs baseline, Radon complexity, Ruff lint, clone check
```

---

## 3. Tools, Frameworks & Libraries Used

### Phase 1 — Static Analysis (`analyzer/`, `dataset/duplication.py`)
| Tool / Library | Version | Purpose in Project |
|---|---|---|
| **Radon** | `6.0.1` | Computes cyclomatic complexity (CC), complexity rank (`A`–`F`), lines of code (LOC), parameter counts, and Maintainability Index (MI). |
| **Ruff** | `0.16.10` | Fast Python linter for code smells, style issues, and anti-patterns (pinned version for consistent rule sets). |
| **Pylint** | `4.1.2` | Deep static analysis for refactoring hints, design smells, and semantic warnings. |
| **Vulture** | `2.16` | Detects unused functions, variables, and dead code. |
| **AST Clone Detector** | Built-in (`dataset/duplication.py`) | Detects duplicated code blocks (≥ 6 duplicated lines) at the function/module level. |
| **Normaliser** | Built-in (`analyzer/normalizer.py`) | Aggregates findings per function and computes a composite `static_score` (0–10) and `static_rank`. |

### Phase 2 — Repository Context Enrichment (`enricher/`, `dataset/`)
| Tool / Library | Version | Purpose in Project |
|---|---|---|
| **GitPython** | `3.1.45` | Mines repository commit history before the cutoff date: file-level churn, defect-linked commits, author counts, and recency. |
| **Function-Level Git Mapper** | Built-in (`enricher/function_history.py`) | Maps commit diffs directly to functions, filtering out sweeping formatting/typing commits (>25 functions) and non-bug commits. |
| **AST Call-Graph Enricher** | Built-in (`enricher/callgraph_enricher.py`) | Counts internal library callers, test references, and visibility (`is_private`). |
| **pytest & pytest-cov** | `9.0.2` / `7.1.0` | Measures function-level and file-level line test coverage (`coverage_enricher.py`) and serves as the baseline test runner. |

### Phase 3 — Retrieval-Augmented Generation (`rag/`)
| Tool / Library | Version | Purpose in Project |
|---|---|---|
| **ChromaDB** | `1.5.5` | Local vector store (`rag/vector_store.py`) indexing formatted debt items for fast similarity lookup. |
| **SentenceTransformers** | `5.3.0` | Generates dense vector embeddings using `sentence-transformers/all-MiniLM-L6-v2` (`rag/embedder.py`). |
| **LangChain / LangChain Community** | `1.2.14` / `0.4.1` | Document and retrieval utilities supporting the RAG pipeline. |

### Phase 4 & 6 — LLM Abstraction, Caching & Validation (`llm/`, `refactoring/`)
| Tool / Library | Version | Purpose in Project |
|---|---|---|
| **Anthropic SDK** | `1.11.0` | Calls Claude models (e.g. `claude-sonnet-4-6`) with structured JSON outputs (`output_config.format`). |
| **OpenAI SDK** | `2.24.0` | Calls OpenAI models (e.g. `gpt-4.1-mini`) and OpenAI-compatible endpoints (Groq, local Ollama). |
| **Pydantic & jsonschema** | `2.12.5` / `4.23.0` | Enforces strict JSON schema validation on all agent outputs. |
| **Disk Cache (`data/llm_cache/`)** | Built-in (`llm/client.py`) | Caches LLM responses keyed by `(model, effort, system, prompt, schema)` for reproducibility and zero-cost re-runs. |
| **python-dotenv** | `1.2.2` | Loads API keys (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY`) and `TECHDEBT_*` overrides from `.env`. |
| **GitHub CLI (`gh`)** | External CLI | Optional PR creation (`refactoring/pull_request.py`) for gate-approved `ai-refactoring/*` branches. |

### Phase 5 — Evaluation, Dashboards & Deployment (`evaluation/`, `dashboard/`, `live/`)
| Tool / Library | Version | Purpose in Project |
|---|---|---|
| **SciPy** | `1.16.1` | Computes rank correlations (Spearman $\rho$, Kendall $\tau$), ROC-AUC, Precision@K, NDCG@10, and bootstrap 95% confidence intervals. |
| **psutil** | `>=5.9,<8` | Resource and memory monitoring during scalability benchmarks (`run_scalability.py`). |
| **Offline HTML Dashboard** | Built-in (`dashboard/template.html`) | Self-contained interactive HTML report (`reports/requests_dashboard.html`) with charts, expert review form, and refactoring diffs. |
| **Live Analysis Server** | Built-in (`live/server.py`, `live/pipeline.py`) | Local HTTP server (`http://127.0.0.1:8600`) that clones any public Git repo and streams all 8 pipeline stages live. |
| **Docker & Compose** | `Dockerfile`, `compose.yaml` | Containerised deployment serving the research dashboard on port `8080`. |
| **GitHub Actions** | `.github/workflows/`, `refactoring/ci/` | Automated test/lint CI (`techdebt.yml`) and target-repo refactoring loop (`ai-refactoring-target.yml`). |

---

## 4. AI Agents Architecture (`agents/`)

The project implements a structured multi-agent architecture in `agents/agents.py` (native JSON-schema chain, default) and `agents/crew_backend.py` (optional **CrewAI** sequential backend). Every agent includes prompt-injection hardening (treating repository code/comments as untrusted data).

### 4.1 Primary Three-Agent Prioritisation Chain (`run_chain`)

1. **Analysis Agent (`analysis_agent`)**
   - **Role:** `Code Analysis Expert`
   - **Goal:** Parse static analysis results and repository context for each issue.
   - **Backstory:** Senior engineer with 10 years of codebase analysis experience.
   - **Output Schema (`ANALYSIS_SCHEMA`):** `summary`, `debt_indicators` (list), `impact_factors` (list), `risk_assessment`.

2. **Priority Agent (`priority_agent`)**
   - **Role:** `Technical Debt Prioritiser`
   - **Goal:** Rank issues by business impact using context retrieved from RAG and the Analysis Agent's findings.
   - **Backstory:** Engineering manager who has led multiple large-scale refactoring programmes.
   - **Scoring Rubric:** Assigns `priority` (`HIGH`, `MEDIUM`, `LOW`) and a 0–100 `priority_score` (`80–100` fix now, `50–79` schedule soon, `20–49` opportunistic, `0–19` leave alone).
   - **Output Schema (`PRIORITY_SCHEMA`):** `priority`, `priority_score`, `reason`.

3. **Refactoring Recommendation Agent (`refactor_agent`)**
   - **Role:** `Refactoring Specialist`
   - **Goal:** Generate concrete, testable refactoring recommendations preserving behaviour and public interfaces.
   - **Backstory:** Staff engineer who specialises in code quality and maintainability.
   - **Refactoring Types:** `extract_method`, `decompose_conditional`, `simplify_logic`, `remove_dead_code`, `deduplicate`, `add_tests`, `split_responsibility`, `improve_error_handling`, `no_action`, `other`.
   - **Output Schema (`RECOMMENDATION_SCHEMA`):** `action`, `refactoring_type`, `expected_benefit`, `risk`.

### 4.2 Additional Specialised Agents

4. **Single-Call Baseline Agent (`single_agent` via `run_single`)**
   - **Role:** `senior software engineer reviewing technical debt`
   - **Purpose:** Cheaper single-prompt ablation baseline returning `priority`, `priority_score`, `reason`, and `action` (`SINGLE_SCHEMA`).

5. **Code Rewriting Agent (`refactor_code_agent` — Phase 6)**
   - **Role:** `Refactoring Specialist`
   - **Goal:** Rewrite a target function to reduce cyclomatic complexity without changing behaviour, signatures, decorators, or docstrings, and without adding external imports.
   - **Output Schema (`REFACTOR_CODE_SCHEMA`):** `new_code` (complete replacement block including private helpers), `explanation`.
   - **Feedback Loop:** If a generated patch fails the Phase 6 CI gate (`pytest`, Radon, Ruff, duplication), the failure output is fed back to `refactor_code_agent` (up to `REFACTOR_MAX_ATTEMPTS = 2`).

### 4.3 CrewAI Backend (`agents/crew_backend.py`)
- Uses `crewai.Agent`, `crewai.Task`, `crewai.Crew`, and `Process.sequential` with Pydantic output models (`_Analysis`, `_Priority`, `_Recommendation`) to mirror the exact same three-agent chain when `crewai` is installed (`--backend crewai`).

---

## 5. Current Evaluation & Readiness Snapshot (`psf/requests`)

Based on the latest saved runs (`reports/requests_evaluation_report.md` & `reports/READINESS.md`):

- **Dataset:** 84 candidate functions in `psf/requests` (snapshot `72eccc8d` before `2024-01-01`; post-cutoff window `2024-01-01` → `2026-10-06`; 5 functions received post-cutoff bug-fix commits).
- **Evaluated Set (72/84 successful items using `ollama/smollm2:1.7b`):**
  - **Context heuristic (no LLM):** `AUC = 0.913`, `P@10(def) = 0.300`, `Spearman ρ(chg) = 0.414`
  - **Static analysis (composite score):** `AUC = 0.818`, `P@10(def) = 0.300`, `Spearman ρ(chg) = 0.389`
  - **Static analysis (complexity only):** `AUC = 0.810`, `P@10(def) = 0.300`, `Spearman ρ(chg) = 0.504`
  - **LLM + RAG (`ollama/smollm2:1.7b`):** `AUC = 0.500`, `P@10(def) = 0.100`, `Spearman ρ(chg) = 0.106`
- **Phase 6 Refactoring (`ollama/codellama:latest`):** 5 functions attempted; 0 passed the CI gate (`test pass rate = 0%`).
- **Readiness Status:**
  - Dataset integrity & snapshot availability: **PASS** (84/84).
  - Measured refactoring experiment: **PASS** (0/5 passed gate).
  - Pending: full 84/84 run + matched no-context ablation with a capable LLM (e.g. `gpt-4.1-mini` or `claude-sonnet-4-6`), and ≥ 2 independent human expert reviewers.

---

## 6. CLI Entry Points & How to Run

| Command | Purpose |
|---|---|
| `python run_live.py` | Starts the Live Analysis Dashboard at `http://127.0.0.1:8600` (and `/research`). |
| `python run_pipeline.py --reports-only` | Regenerates evaluation metrics, offline HTML dashboard, and readiness audit without API calls. |
| `python run_dataset.py` | Builds the temporal-split dataset (Phases 1–2 + ground truth). |
| `python run_prioritisation.py --dry-run` | Previews Phase 4 RAG retrieval, prompts, and token/cost estimates. |
| `python run_prioritisation.py` | Runs Phase 4 LLM prioritisation (use `--no-context` for ablation). |
| `python run_evaluation.py` | Runs Phase 5 statistical evaluation and writes `reports/requests_evaluation_report.md`. |
| `python run_dashboard.py` | Builds the self-contained `reports/requests_dashboard.html`. |
| `python run_refactoring.py` | Runs Phase 6 patch generation and the local CI gate. |
| `python run_doctor.py` | Runs the readiness audit (`reports/READINESS.md`). |
| `python -m pytest tests -q` | Runs the unit and pipeline test suite. |
