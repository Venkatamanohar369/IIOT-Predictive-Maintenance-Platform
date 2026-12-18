## Summary
Briefly describe the changes and which component(s) they affect (`simulator`, `backend`, `frontend`, `scripts`, `docs`).

## Verification Checklist
- [ ] Ran `python plantpulse.py test` (all `pytest` suites + frontend `tsc -b && vite build` passed)
- [ ] If ML/signal physics changed, re-ran `python plantpulse.py evaluate --trials 100`
- [ ] Updated `README.md` or `docs/` if CLI commands, API endpoints, or academic metrics changed
