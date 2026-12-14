# Talent Scout Studio — engineering decisions

[Project overview](../README.md) · [Sample reports](../samples/README.md)

## Why use a graph?

Two decisions determine how much work the agent should do. Does it understand the hiring request? Does it have enough relevant evidence? Explicit [LangGraph routes](../scout/graph.py) make both decisions testable. The [typed state](../README.md#architecture) carries the request, answers, plan, ads, judgments, warnings and final brief across nodes.

## Where the user stays in control

A vague request such as “Engineer, Texas” triggers `interrupt()`. An in-memory checkpointer saves progress. The [runtime](../scout/runtime.py) uses `Command(resume=answer)` on the same thread to continue. A clear request skips clarification. The web app also pauses for plan approval, including after edits. Restarting the process loses active checkpoints. Local SQLite or browser storage retains currency, work mode and seniority across sessions. A dated ECB rate supports currency conversion when available.

## How evidence becomes a brief

The model selects title indices and page depth through a LangChain tool. The server bounds those choices and controls location and dates. After deduplication, LangGraph sends batches of 20 ads to at most two concurrent workers. The merge step joins results by posting ID. If relevant ads fall short of the target, the graph can broaden the search twice.

The model extracts relevance, skills and supporting quotes. [Python](../scout/analysis.py) counts each skill once per posting and calculates salary quartiles from usable annualized midpoints. [Pydantic](../scout/models.py) validates the output. This separation lets a reviewer trace numerical claims back to ads.

## Where the results can mislead

The [Austin sample](../samples/ambiguous_live/brief.md) contained 52 relevant ads, but only 17 supported the salary estimate. In [Bangalore](../samples/clear_live/brief.md), just one did. Missing pay stays missing. Confidence ratings reflect evidence volume and coverage. They are engineering heuristics, not statistical intervals.

Short snippets can hide qualifications, changed reposts can survive deduplication, and model classifications can be wrong. Rate limits can reduce coverage. Ads measure employer activity, so the hiring outlook remains provisional.

## Next steps

I would measure relevance and extraction accuracy against manually labeled ads, improve employer matching and validate the outlook against candidate availability and actual hiring times.
