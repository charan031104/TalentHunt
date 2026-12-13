# Talent Scout Studio · V4

A chat-first talent market research agent for customer success teams. It converts a hiring request into an auditable market brief using LangGraph, LangChain and real Adzuna job ads. The UI is live-only; synthetic data is restricted to tests and clearly labeled sample fixtures. Gemini is the default; OpenAI is not required.

## Quick start (Windows PowerShell)

Python 3.11 or 3.12 recommended. Extract the ZIP and open **the folder containing app.py**.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

If PowerShell blocks activation, use `.\.venv\Scripts\python.exe` directly instead of `python` in the remaining commands.

Get a Gemini key from https://aistudio.google.com/apikey and Adzuna credentials from https://developer.adzuna.com/. Put them in `.env` (never commit it):

```dotenv
LLM_PROVIDER=gemini
GOOGLE_API_KEY=your_key
GEMINI_MODEL=gemini-3.5-flash-lite
ADZUNA_APP_ID=your_id
ADZUNA_APP_KEY=your_key
SCOUT_PERSIST_PREFERENCES=true
```

The model must be available to your account and support tool calling and structured output. Check the model catalog and quota if a model fails. Free-tier eligibility is not guaranteed. Do not enable paid billing unless you intend to pay. The app will not automatically switch providers.

```powershell
python -m pytest -q
python -m streamlit run app.py
```

Open http://localhost:8501. The local app uses Streamlit's native sidebar close/open controls. The sidebar contains only new research and completed session history; no settings, model selector or offline mode. On the opening screen, enter a role and location or choose a starter request.

## How to use it

1. Enter `Senior AI Engineer`. Answer the missing location questions. Optional seniority, work arrangement and explicit must-have technologies are respected; unspecified optional filters do not force a pause.
2. Review the search plan in chat. `Approve` starts retrieval. `Edit titles: AI Engineer, Machine Learning Engineer`, `Edit days: 60` and `Edit target: 100` revise the plan and pause again for approval. Changing role or location before approval requires new research. `Cancel research` cancels a pending run.
3. Real ads are fetched, normalized, deduplicated, assessed in batches and summarized. Up to two broadening rounds may expand title variants and the date window up to 90 days; location and role constraints are not intentionally relaxed. The search plan discloses this.
4. Browse summary, salary quartiles, skills, employers, work-mode distribution, evidence and audit tabs. Export JSON, Markdown or PDF. Use the code-block copy control for Markdown.
5. Ask `Only show remote roles`, `Exclude jobs without salaries`, `Make the tone more consultative`, `Why is Python ranked first?`, or `Research the same role in Hyderabad instead`. Filtering recomputes the current sample, never reclassifies rejected ads. Scope changes require a new approved run. The original report is saved in the session revision/history list. Report rewriting changes the executive summary only. Unsupported company-size or candidate-supply requests are not guessed.
6. Say `Remember currency INR` or `Always show salaries in INR and annual LPA` to save the currency preference. Compensation is always annual; native currency is retained when FX data is unavailable. `Reset preferences` clears the saved preference. Explicit currency overrides a stored default.

### Live CLI and two required sample runs

```powershell
python -m scout.cli "Data Analyst, Bangalore" --target 50 --out samples/clear_live
python -m scout.cli "Engineer, Texas" --target 50 --out samples/ambiguous_live
```

CLI clarification is still real `interrupt()` / `Command(resume=...)`; plan approval is optional in CLI (`--approve-plan`), enabled in the UI. A clear request should skip clarification; the ambiguous example should pause for discipline and geography. The commands save JSON, Markdown, PDF and questions.json. **Check the actual outputs before submission.** Included `*_fixture` folders contain synthetic examples, not evidence of real API execution. They do not fulfill the two live-run deliverables. To regenerate them offline: `python -m scripts.generate_fixture_samples`.

## Architecture

```mermaid
flowchart TD
  A[Intake + saved preferences] --> B{Request clear?}
  B -- no --> C[Clarification interrupt]
  C --> A
  B -- yes --> D[Search plan]
  D --> E{Review enabled?}
  E -- yes --> F[Approval interrupt]
  F -- edited --> F
  F -- approved --> G[Model-bound jobs tool]
  E -- no --> G
  G --> H[Dispatch 20-ad batches with Send]
  H --> I[Parallel extraction]
  I --> J[Merge evidence by posting ID]
  H -- no new ads --> J
  J --> K{Enough relevant ads or retry limit?}
  K -- no --> L[Broaden]
  L --> G
  K -- yes --> M[Deterministic aggregation + Pydantic Brief]
  M --> N[Chat dashboard and exports]
  N --> O[Follow-up classifier]
  O -- filter --> M
  O -- rewrite or explain --> N
  O -- new market --> A
```

The final follow-up routes run in the application layer, not as a cyclic graph after `END`. New research creates a new graph thread; local filters/rewrite use a copied state snapshot. The graph owns the two required routing decisions.

### Typed graph state (scout/graph.py)

| Field | Responsibility |
|---|---|
| `raw`, `request` | Original text and Pydantic-normalized hiring criteria |
| `qa`, `questions` | Actual clarification and approval transcript; current questions |
| `preferences` | Validated currency preference from Store before intake |
| `plan`, `approve_plan` | Search titles/location/window/target, whether plan review is enabled |
| `approval_confirmed`, `approval_attempts` | Explicit confirmation; six-attempt cap |
| `postings` | Unique normalized ads (max 300 retained) |
| `judgments` | Relevance and extracted evidence by ID |
| `batch_results` | Append-only parallel worker results; `operator.add` reducer |
| `analysed_batches` | Cursor marking worker results already merged |
| `searches`, `warnings`, `retries` | Auditable API queries, limitations, max two broadening rounds |
| `as_of`, `source` | Time anchor and provider attribution |
| `brief` | Validated final report serialized to JSON primitives |

`InMemorySaver` keeps a thread's checkpoint across pauses in the same process. `Send` dynamically fans out 20-posting batches; concurrency is capped at two in `Run.config`. Workers return independent partial results; only the merge node updates canonical judgments. Models extract facts, never calculate reported metrics. The LangChain `@tool` accepts only title index and bounded page count; geography, time window and credentials remain server controlled. Six page calls per round, three rounds maximum, with bounded HTTP retries. The model chooses the tool arguments; a bounded deterministic fallback is logged if tool selection fails.

### Evidence and confidence

- Demand = relevant unique sampled ads, not total open positions. Provider counts are query-specific and must not be summed. Report includes recency, top named employers, and sample coverage.
- Salary: only explicitly non-predicted positive ordered min/max bounds in the native currency. Midpoint per ad; annualize monthly ×12, weekly ×52, hourly ×2,080 only for full-time ads. Linear P25/P75 and median over usable midpoints. Pay disclosure may include a single valid bound and is distinct from usable ranges. No FX or pay imputation.
- Skills: count once per posting; aliases such as Postgres/PostgreSQL merged; exact supporting excerpts checked. Required/preferred categories require explicit keywords in the quote. Unclassified skills remain unclassified. Work-mode categories include unknown. Qualitative patterns are recurring exact excerpts, not invented industry conclusions.
- Confidence: High ≥50 supporting ads, ≥70% coverage and no mixed/partial evidence; Medium ≥15 supporting ads and ≥30% coverage; Low otherwise. These are engineering thresholds, not calibrated confidence intervals.
- Outlook: one provisional label. Competitive is a conservative default; Hard to fill flags strong sampled demand (≥100 relevant, ≥30 named employers, ≥60 recent, ≥70% assessed coverage and no mixed flag). Favourable is not inferred from low ads: candidate supply is unknown. This heuristic is not a measured difficulty score, and may be sensitive to sampling choices. No promises of candidate-pool growth.

## Memory and security

`scout/memory.py` uses LangGraph `SqliteStore` for currency preferences in the local single-user app (`~/.talent-scout-studio/preferences.sqlite`). It stores no credentials or job descriptions. For non-loopback or shared hosting, use `SCOUT_PERSIST_PREFERENCES=false`: the UI uses session-isolated `InMemoryStore` instead. The local profile is intentionally single-user, not authenticated multi-tenant storage; do not expose it through a reverse proxy. Preferences survive local restarts; active runs and chat history do not. Reset is logical deletion, not guaranteed forensic erasure.

Provider controls and credentials are server-side `.env`. No arbitrary web scraping, filesystem tools or arbitrary URLs can be called by the model. Job descriptions are untrusted, model schemas are validated, output rendered as text, source links restricted to HTTPS, errors sanitized, external tracing disabled in runtime. Source links still lead to external pages and are not independently checked. Local deployment only by default. User text and public snippets go to the configured model; do not input confidential data. No automated fallback to a paid model. Production hosting would need authentication, rate quotas, secret management, a privacy review and dependency/security audit.

## Tests and limitations

`python -m pytest -q` runs core statistics, API adapter mocks, safety, revisions, memory interface, PDF and (with dependencies installed) actual LangGraph, SQLite Store and Streamlit AppTest integration. `docs/TEST_RESULTS.txt` records what was actually executed. A skipped suite is not a pass. A real Gemini/Adzuna run and browser visual checks are still required. Dependency ranges are not a verified lockfile; after passing local tests, freeze tested versions in your environment. No claim of exhaustive market coverage, independently active ads, candidate supply, exact hiring difficulty, startup classification, or cross-currency compensation. Model relevance, snippets and evidence classification can be imperfect. Plan date broadening can expand the original window (shown upfront); avoid treating it as a strict contractual filter. No production deployment included. PDF uses built-in Latin fonts; multilingual ad names may not display perfectly.

### Source map

`app.py` (UI), `scout/graph.py` (agent), `models.py` (schemas), `jobs.py` (Adzuna), `enrichment.py` (evidence checks), `analysis.py` (aggregation), `refinement.py` (follow-ups), `memory.py` (preferences), `providers.py` (LLM factory), `runtime.py` (thread lifecycle), `export.py` (PDF), `cli.py` (live samples), `dashboard.py` (charts), `tests/` (verification). `docs/WRITEUP.md` is the one-page write-up; `docs/DEMO.md` and `docs/SUBMISSION.md` guide final deliverables.

Reference docs: https://docs.langchain.com/oss/python/langgraph/graph-api ; https://pypi.org/project/langgraph-checkpoint-sqlite/ ; https://developer.adzuna.com/ ; https://ai.google.dev/gemini-api/docs/pricing . Verify provider terms and licensing before commercial use.
