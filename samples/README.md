# Sample reports

[Project overview](../README.md) · [Engineering write-up](../docs/WRITEUP.md)

## Saved Adzuna searches

These reports capture two runs from 13 December 2026. The JSON files include evidence IDs and posting metadata. External listings may expire.

| Request | Relevant ads | Usable salary ranges | Files |
| --- | ---: | ---: | --- |
| Engineer, Texas | 52 | 17 | [Brief](ambiguous_live/brief.md) · [JSON](ambiguous_live/brief.json) · [Questions](ambiguous_live/questions.json) · [PDF](ambiguous_live/brief.pdf) |
| Data Analyst, Bangalore | 19 | 1 | [Brief](clear_live/brief.md) · [JSON](clear_live/brief.json) · [Questions](clear_live/questions.json) · [PDF](clear_live/brief.pdf) |

The clear request produced an empty question list. The ambiguous request paused for a discipline and location. The user selected software engineering in Austin.

## Reproduce the runs

Complete the [local setup](../README.md#quick-start-windows-powershell) first. Run these commands from the repository root to keep the original samples intact.

```powershell
python -m scout.cli "Data Analyst, Bangalore" --target 50 --out runs/clear
python -m scout.cli "Engineer, Texas" --target 50 --out runs/ambiguous
```

For the second run, answer `Software Engineer in Austin, Texas, USA`. Add `--approve-plan` to review the plan in the CLI. New searches can return different results.

## Synthetic examples

The [clear fixture](clear_fixture/brief.md) and [ambiguous fixture](ambiguous_fixture/brief.md) illustrate report formatting with simulated data. Exclude them from market comparisons.
