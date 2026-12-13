# Samples

`clear_fixture` and `ambiguous_fixture` are deliberately synthetic, offline report examples, not recorded live graph runs. They contain generated JSON, Markdown, PDF and simulated question history. Never submit them as real market evidence.

Generate the assessment's two actual sample runs after configuring your private API keys:

```powershell
python -m scout.cli "Data Analyst, Bangalore" --target 50 --out samples/clear_live
python -m scout.cli "Engineer, Texas" --target 50 --out samples/ambiguous_live
```

Verify clarification behavior and market evidence before committing actual reports. Check any restrictions on sharing raw job ad content or links under your API agreement. If a live run has no evidence, troubleshoot rather than inventing results. The clear CLI run skips plan review by default; `--approve-plan` opts in.
