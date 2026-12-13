# Before submitting

- [ ] Install the dependencies on Python 3.11/3.12 and run the entire test suite; resolve every failed or skipped framework test.
- [ ] Set `.env` privately; verify Gemini model access and Adzuna API quota. Check the app in your actual browser, including sidebar close/reopen, both pauses, report revisions, memory after restart and exports.
- [ ] Run the clear CLI example and verify no clarification; run the ambiguous CLI example and verify actual clarification and same-thread resumption. Inspect source links and verify each metric. Save genuine JSON, Markdown and questions.json in `samples/clear_live` and `samples/ambiguous_live` (PDF is extra). Fixtures alone are not live runs.
- [ ] Review provider terms and remove any private data; do not publish this confidential assessment PDF. Verify `.env`, tokens, SQLite files and virtual environment are excluded.
- [ ] Create a public GitHub repository with meaningful commits. Example commit sequence: `feat: implement checkpointed research graph`, `feat: add evidence-backed analysis and chat workflow`, `test: cover edge cases and add sample outputs`, `docs: document setup and tradeoffs`. Do not manufacture commit history or claim code was manually written if AI assisted.
- [ ] Link `docs/WRITEUP.md` directly from GitHub. Update its validation paragraph with actual local results. Record your own 2–3 minute screen walkthrough; explain each state field and limitation.
- [ ] Optional: controlled deployment. Do not expose a public unrestricted API-consuming app; disable persistent local memory for shared mode, configure secrets, authentication/rate limits, and verify access. Streamlit binds to localhost by default.
- [ ] Submit the public repository URL, write-up URL and recording URL. Verify permissions from another browser.

## Suggested Windows commands

```powershell
python -m pytest -q
python -m scout.cli "Data Analyst, Bangalore" --target 50 --out samples/clear_live
python -m scout.cli "Engineer, Texas" --target 50 --out samples/ambiguous_live
git init
git status --short
git add .
git diff --cached --stat
git commit -m "feat: build evidence-backed talent market scout"
```

Before pushing, inspect staged files and confirm no secrets or confidential assessment. Create a public repository yourself and follow GitHub's push instructions. The ZIP does not create or publish a repository, deploy an app, obtain API credentials or record a demo.
