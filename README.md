# Django Wallet-Based Per-Minute Session Billing

A Django REST Framework implementation of prepaid wallet billing for one-to-one consultation sessions.

## Setup

### Prerequisites

- Python 3.11 or newer
- pip
- SQLite for local development
- PostgreSQL can be used by replacing the `DATABASES` setting

### Install locally

From the project directory:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py check
pytest
python manage.py runserver
```

SQLite is used locally. The models are PostgreSQL-compatible.

On Windows, activate the environment with `.venv\\Scripts\\activate` instead of `source .venv/bin/activate`.

The API is available at `http://127.0.0.1:8000/` after starting the development server.

### Optional PostgreSQL configuration

For PostgreSQL, set `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, and `POSTGRES_PORT` before running migrations. The project automatically uses PostgreSQL when `POSTGRES_DB` is set; otherwise it uses SQLite. Do not commit database credentials or secret keys.

### Verify the installation

Run Django checks and the test suite independently when troubleshooting:

```bash
python manage.py check
pytest -q
```

## Authentication

Register either a user or provider through the shared registration endpoint:

- `POST /api/auth/register/` with `username`, `email`, `password`, and `role`
- `role` must be either `USER` or `PROVIDER`
- A zero-balance wallet is created automatically

Obtain a JWT with `POST /api/token/`:

```json
{"username": "alice", "password": "password"}
```

Send the returned access token as `Authorization: Bearer <token>`.

### Quick API flow

1. Register a `USER` and a `PROVIDER` with `POST /api/auth/register/`.
2. Obtain a JWT for each account with `POST /api/token/`.
3. Create a recharge with `POST /api/wallet/recharges/`.
4. Complete the recharge with `POST /api/wallet/recharges/{reference}/callback/`.
5. Create a consultation with `POST /api/sessions/`.
6. Assign and accept it using the provider token.
7. Start it using the user token.
8. Trigger periodic billing with `POST /api/sessions/{uuid}/bill/`.
9. End it using the user or provider token.

All protected requests require:

```text
Authorization: Bearer <access-token>
```

## Main endpoints

- `GET /api/wallet/`
- `POST /api/wallet/recharges/`
- `POST /api/wallet/recharges/{reference}/callback/` with optional `{"status": "failed"}` for a failed mock callback
- `POST /api/sessions/`
- `POST /api/sessions/{uuid}/assign/`
- `POST /api/sessions/{uuid}/accept/`
- `POST /api/sessions/{uuid}/start/`
- `POST /api/sessions/{uuid}/bill/`
- `POST /api/sessions/{uuid}/end/`

## Design decisions

- Monetary values use `DecimalField`.
- Wallet and session mutations use database transactions and row locks.
- A unique `(session, minute_number)` constraint makes billing idempotent.
- A conditional unique constraint prevents multiple active sessions per user.
- A start requires at least five times the session's fixed per-minute cost.
- A failed next-minute charge completes the session without making the wallet negative.
- Failed recharge callbacks update the transaction status without crediting the wallet.

## State diagram

The detailed state and entity relationship diagrams are available in [docs/diagrams.md](docs/diagrams.md).

```mermaid
stateDiagram-v2
    [*] --> unassigned
    unassigned --> assigned: assign
    assigned --> accepted_by_provider: accept
    accepted_by_provider --> in_progress: start
    in_progress --> completed: user/provider end
    in_progress --> completed: insufficient balance
```

### Viewing the diagrams

The complete diagrams are stored in [docs/diagrams.md](docs/diagrams.md).

#### VS Code

1. Open `docs/diagrams.md`.
2. Press `Ctrl+Shift+V` to open the Markdown preview.
3. Use `Ctrl+K`, then `V` to open the preview beside the editor.

If Mermaid blocks appear as plain text, install a VS Code extension that supports Mermaid in Markdown, such as **Markdown Preview Mermaid Support**, and reopen the preview.

#### GitHub

Commit and push `docs/diagrams.md` to GitHub. GitHub renders the `mermaid` blocks automatically when viewing the file.

#### Mermaid Live Editor

Copy either Mermaid code block from [docs/diagrams.md](docs/diagrams.md) into [Mermaid Live](https://mermaid.live) to preview or export the diagram.

## Tests

Run all automated tests with:

```bash
pytest
```

The tests cover registration, authentication, wallet and recharge flows, state transitions, per-minute billing, insufficient balance, duplicate callbacks, duplicate billing, role permissions, and API error responses.