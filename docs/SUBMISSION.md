# Review guide

[Project overview](../README.md) · [Engineering write-up](WRITEUP.md) · [All samples](../samples/README.md)

## Review the results without API keys

1. Open the [Austin brief](../samples/ambiguous_live/brief.md). The user asked for an engineer in Texas. The [clarification history](../samples/ambiguous_live/questions.json) explains how the request became a software engineering search in Austin.
2. Check the salary finding in the [Austin JSON](../samples/ambiguous_live/brief.json). Search for `us:6002043567` to trace one supporting ID from the insight to the posting record.
3. Compare the [Bangalore brief](../samples/clear_live/brief.md). Only one posting had usable salary data. The low confidence rating signals that this figure is too weak to set a market salary band.

## Run the application locally

Follow the [Windows setup instructions](../README.md#quick-start-windows-powershell). Live requests use your provider accounts and may incur charges.

| Action | Expected behavior |
| --- | --- |
| Enter `Engineer, Texas` | The graph pauses for clarification. |
| Reply `Software Engineer in Austin, Texas, USA` | The app presents a search plan. |
| Enter `Edit days: 60` | The app shows the revised plan for approval. |
| Enter `Approve` | The agent searches for ads and prepares a brief. |
| Start new research with `Data Analyst, Bangalore` | The app can proceed directly to plan review. |

See the [graph implementation](../scout/graph.py) and [tests](../tests/) for routing and failure handling.
