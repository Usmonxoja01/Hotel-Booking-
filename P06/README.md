# P06 · Make the borders real in the code

**Deliverables of this practice:** Four modules with contracts, three border checks (test_contracts.py), ADR-001, page 'Modules'.

> **Note.** From P06 on, this folder contains the project code as it stands at the end of the course (P12c); features of later practices are switched on by environment variables (see `.env.example`). The *documents* in `docs/` are cumulative up to this practice.

## Run
```bash
pip install -r requirements.txt
python -m unittest       # in-memory tests; PostgreSQL/Redis tests are skipped without services
python main.py --demo
python main.py            # web app on http://localhost:5080
# with Docker: docker compose up -d --wait   (see .env.example for the environment variables)
```

## Folder
`docs/` holds requirements, design notes and everything written so far; `docs/diagrams.drawio` opens in app.diagrams.net.
