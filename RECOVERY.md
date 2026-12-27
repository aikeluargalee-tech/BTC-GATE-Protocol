# BTC-GATE-Protocol — Full Recovery Guide

This archive is a complete snapshot of `BTC-GATE-Protocol` (code, git history, `SPEC_v1.2.md`, `config.yaml`, `calendar.json`, `.env`, SQLite `data/gate.db`, `journal.md`, `journal.csv`, and latest `pack*` outputs).

## 1. Restore Locally or on a Fresh VPS
1. Extract `BTC-GATE-Protocol-recovery-*.zip` into your target directory (e.g. `btc-gate-protocol`).
2. Verify `.env` is present in the root folder (contains `FRED_API_KEY=...`). If missing, create `.env` with `FRED_API_KEY=<your_key>`.
3. Install Python 3.11+ dependencies:
   ```bash
   cd btc-gate-protocol
   pip install -e .
   ```
4. Verify everything works:
   ```bash
   python -m unittest discover -s tests -v
   gate check
   gate tui
   ```

## 2. Restore GitHub Repository & Actions (if needed)
1. Create a new GitHub repo (e.g. `BTC-GATE-Protocol`) and push this restored directory:
   ```bash
   git remote set-url origin https://github.com/<your-user>/BTC-GATE-Protocol.git
   git push -u origin main
   ```
2. In GitHub **Settings → Secrets and variables → Actions**, add:
   - `FRED_API_KEY` (from `.env`)
3. In GitHub **Settings → Pages**, set source to `main` branch (`/`).
4. In **Actions**, enable workflows and run `build gate pack` manually once to confirm.

## 3. Google Sheets Sync
```excel
=IMPORTDATA("https://raw.githubusercontent.com/<your-user>/BTC-GATE-Protocol/main/journal.csv")
```
