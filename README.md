# Textile Manufacturing ERP
An independent **SAP-aligned business-process simulation**, not SAP software or a live client implementation. FastAPI + SQLAlchemy + PostgreSQL (Docker) or SQLite for local demos, responsive HTML/CSS and Plotly. Synthetic data only.

## Demo workflow
Use the admin account to run the full cycle or switch between role accounts. Sales → Create 1,000 T-shirts at 35,000 paise per unit (₹350). Production → Plan. The BOM calls for 200 g cotton and 5 m thread per T-shirt. Opening stock is 100,000 g cotton and 10,000 m thread; one request for 100,000 g cotton is generated. Procurement → Approve PO, warehouse receives, finance records supplier payment. Production → Start production. Quality → Inspect 1,000 accepted and 0 rejected. Finance → Invoice. Delivery → Dispatch and mark delivered. Finance → Record payment. Analytics and administration reflect the actual transactions.

## Run with Docker Desktop
Copy `.env.example` to `.env`, set distinct random alphanumeric passwords for DB and every role, then `docker compose up --build`. Open http://localhost:8000 and authenticate as `admin` with the configured password. `docker compose down` stops services without removing data. To reset the synthetic demo, `docker compose down -v` removes its database volume (destructive). Do not expose this prototype publicly.

## Run without Docker (Windows PowerShell)
```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:ERP_PASSWORD_ADMIN = 'replace-with-unique-local-password'
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```
Use the local SQLite database and open http://localhost:8000. Set other `ERP_PASSWORD_<ROLE>` variables before starting to exercise role separation. The browser uses HTTP Basic authentication; use separate browser profiles for different roles. API: `/docs`. No passwords are committed. Password identities represent demo roles, not individual employees.

## Validation
`python -m pytest -q` runs integration tests using isolated SQLite databases. GitHub Actions is provided to run the same tests on SQLite and disposable PostgreSQL (`erp_test`). Do not point tests at an operational database. See `docs/VALIDATION.md` for actual verification and `docs/DESIGN.md` for business process mapping and UAT.

## Scope limits
Single seeded product, fixed BOM and supplier. Purchase requests become POs on approval; no separate requisition table. Shortages are calculated at planning time, stock is checked again when producing; no inventory reservation or rescheduling engine. Quality failures hold the order; rework/replacement is not implemented. Finance records simulated receivables/payables, not an FI general ledger, tax or payment integration. Fixed role accounts and admin audit view; no user-management CRUD. Browser interface uses custom CSS (not Bootstrap). No production deployment, concurrency load testing, external integration or SAP certification claimed.
