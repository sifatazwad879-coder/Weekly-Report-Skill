# everai-weekly

Automated weekly status report on EverAI Limited / Candy.ai.

- **Schedule:** every Saturday 09:00 Asia/Dhaka, run by a Claude scheduled task that follows [RUNBOOK.md](RUNBOOK.md).
- **Output per week:** `reports/<year>-W<ww>/` → PDF, Word (.docx), `web.html`, `content.json` (the written content), `peers.csv` (live peer prices).
- **Web page:** republished each week to the private link in `config.json` → `artifact_url`.
- **Baseline:** `reports/2026-W48/` holds the original 9-page Week 48 report plus a baseline `content.json` and live `peers.csv`.

## Build an edition by hand
```bash
python3 scripts/fetch_peers.py config.json reports/2026-W49/peers.csv
# write reports/2026-W49/content.json (see examples/content.example.json)
python3 scripts/build_report.py reports/2026-W49 --prev-peers reports/2026-W48/peers.csv
```
Requires Python 3 with `python-docx`, and Node with Playwright + Chromium. Peer prices come from Yahoo Finance's chart API (`query1.finance.yahoo.com`).
