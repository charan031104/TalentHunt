# Talent Scout Studio

A customer success manager can turn a hiring request into a market brief with salary benchmarks, hiring activity, skills and links to the underlying job ads.

**[Engineering write-up](docs/WRITEUP.md) · [Sample reports](samples/README.md) · [Architecture](#architecture) · [Review guide](docs/SUBMISSION.md)**

## Explore the results

Open either saved report without installing Python or supplying API keys.

| Hiring request | Agent decision | Result |
| --- | --- | --- |
| [Engineer, Texas](samples/ambiguous_live/brief.md) | Asked for the discipline and location | 52 relevant software engineering ads in Austin, including 17 with usable pay |
| [Data Analyst, Bangalore](samples/clear_live/brief.md) | Skipped clarification | 19 relevant ads, only one with usable pay |

The agent uses LangGraph to manage the workflow and LangChain to call Adzuna. Gemini extracts evidence by default. Python calculates the statistics and Pydantic validates the brief.

## Quick start (Windows PowerShell)

Python 3.11 or 3.12 recommended. Extract the ZIP and open **the folder containing app.py**.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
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

Open http://localhost:8501. The local app uses Streamlit's native sidebar close/open controls. The sidebar contains new research, saved preferences and recent conversations; no settings, model selector or offline mode. On the opening screen, enter a role and location or choose a starter request.

## How to use it

1. Enter `Senior AI Engineer`. Answer the missing location questions. Optional seniority, work arrangement and explicit must-have technologies are respected; unspecified optional filters do not force a pause.
2. Review the search plan in chat. `Approve` starts retrieval. `Edit titles: AI Engineer, Machine Learning Engineer`, `Edit days: 60` and `Edit target: 100` revise the plan and pause again for approval. The inline form also edits the primary role (first title), location, country, seniority, work mode, required skills and currency. Press Enter after each skill. Changed settings apply only to the current run and require a fresh approval before retrieval. `Cancel research` cancels a pending run.
3. Real ads are fetched, normalized, deduplicated, assessed in batches and summarized. Up to two broadening rounds may expand title variants and the date window up to 90 days; location and role constraints are not intentionally relaxed. The search plan discloses this.
4. Browse summary, salary quartiles, skills, employers, work-mode distribution, evidence and audit tabs. Export JSON, Markdown or PDF. Use the code-block copy control for Markdown.
5. Ask `Only show remote roles`, `Exclude jobs without salaries`, `Make the tone more consultative`, `Why is Python ranked first?`, or `Research the same role in Hyderabad instead`. Filtering recomputes the current sample, never reclassifies rejected ads. Scope changes require a new approved run. The original report is saved in the session revision/history list. Report rewriting changes the executive summary only. Unsupported company-size or candidate-supply requests are not guessed.
6. Say `Remember currency INR` or `Always show salaries in INR and annual LPA` to save the currency preference. Compensation is always annual; native currency is retained when FX data is unavailable. `Reset preferences` clears the saved preference. Explicit currency overrides a stored default.

### Reproduce the samples

Follow the [CLI instructions](samples/README.md#reproduce-the-runs) to create fresh reports in separate folders. Results vary as ads change.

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
| `preferences` | Validated currency, seniority and work mode defaults |
| `fx` | Dated conversion rate reused for filtered reports |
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
- Salary: only explicitly non-predicted positive ordered min/max bounds in the native currency. Midpoint per ad; annualize monthly ×12, weekly ×52, hourly ×2,080 only for full-time ads. Linear P25/P75 and median over usable midpoints. Pay disclosure may include a single valid bound and is distinct from usable ranges. The app converts annual midpoints using [ECB rates](https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml) up to seven days old. It records the date and rate or explains why it retained native pay.
- Skills: count once per posting; aliases such as Postgres/PostgreSQL merged; exact supporting excerpts checked. Required/preferred categories require explicit keywords in the quote. Unclassified skills remain unclassified. Work-mode categories include unknown. Qualitative patterns are recurring exact excerpts, not invented industry conclusions.
- Confidence: High ≥50 supporting ads, ≥70% coverage and no mixed/partial evidence; Medium ≥15 supporting ads and ≥30% coverage; Low otherwise. These are engineering thresholds, not calibrated confidence intervals.
- Outlook: one provisional label. Competitive is a conservative default; Hard to fill flags strong sampled demand (≥100 relevant, ≥30 named employers, ≥60 recent, ≥70% assessed coverage and no mixed flag). Favourable is not inferred from low ads: candidate supply is unknown. This heuristic is not a measured difficulty score, and may be sensitive to sampling choices. No promises of candidate-pool growth.

## Memory and security

Currency, work mode and seniority apply to new searches. The approval screen shows the effective settings. Explicit requests take priority. Clear individual defaults or all preferences in the sidebar.

Local single-user mode saves defaults in ~/.talent-scout-studio/preferences.sqlite. On shared hosts set SCOUT_PERSIST_PREFERENCES=false. Each server session uses an isolated store restored from this browser's site storage on refresh. Anyone using the same browser profile on that site can access these defaults. Clearing site data or closing a private session can remove them. If SQLite cannot open, the UI also uses browser storage.

### Conversation history

After each reply the sidebar saves the ten most recently updated chats, including completed reports and revisions, in this browser’s IndexedDB. Select a title to reopen it after refresh. A pending clarification or approval reopens at the human review step on a fresh thread. Reopening does not repeat the search. Waiting for an in-flight request to finish before refreshing avoids losing that turn.

History stays in this browser profile on this site. Anyone with access to that profile can read it. Use the × beside a title to delete the conversation or clear site data to remove all local history. Private browsing and blocked storage can prevent retention. Export important reports before clearing history.

Provider controls and credentials are server-side `.env`. No arbitrary web scraping, filesystem tools or arbitrary URLs can be called by the model. Job descriptions are untrusted, model schemas are validated, output rendered as text, source links restricted to HTTPS, errors sanitized, external tracing disabled in runtime. Source links still lead to external pages and are not independently checked. Local deployment only by default. User text and public snippets go to the configured model; do not input confidential data. No automated fallback to a paid model. Production hosting would need authentication, rate quotas, secret management, a privacy review and dependency/security audit.

## Tests and limitations

Run `python -m pytest -q` from the project root. The local suite passed 65 tests, including plan editing, conversation recovery, preference persistence, salary conversion and Markdown export. The [earlier validation log](docs/TEST_RESULTS.txt) covers the original 50 tests.

- Job postings reflect sampled employer demand. Listings may expire, and short descriptions can omit skills or pay.
- A search can expand its date window. Check the final plan in the run notes.
- The hiring outlook cannot establish candidate supply or time to hire.
- Dependency ranges allow version differences. PDF exports use Latin fonts that may omit some characters.

## Code guide

| Area | Files |
| --- | --- |
| Interface and charts | [Streamlit app](app.py), [dashboard](scout/dashboard.py) |
| Workflow | [Graph](scout/graph.py), [thread lifecycle](scout/runtime.py), [schemas](scout/models.py) |
| Data and models | [Adzuna](scout/jobs.py), [providers](scout/providers.py), [evidence checks](scout/enrichment.py) |
| Research and follow-ups | [Analysis](scout/analysis.py), [refinement](scout/refinement.py), [preferences](scout/memory.py) |
| Outputs and validation | [PDF](scout/export.py), [CLI](scout/cli.py), [tests](tests/) |

## References

[LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) · [SQLite checkpoints](https://pypi.org/project/langgraph-checkpoint-sqlite/) · [Adzuna API](https://developer.adzuna.com/) · [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing)
