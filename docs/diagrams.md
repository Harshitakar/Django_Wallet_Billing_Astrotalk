# System Diagrams

## Consultation session state diagram

```mermaid
stateDiagram-v2
    [*] --> unassigned
    unassigned --> assigned: provider assigns
    assigned --> accepted_by_provider: provider accepts
    accepted_by_provider --> in_progress: user starts
    in_progress --> completed: user ends
    in_progress --> completed: provider ends
    in_progress --> completed: system ends on insufficient balance
    completed --> [*]
```

Invalid transitions are rejected with HTTP 400. A user cannot have more than one `in_progress` session.

## Entity relationship diagram

```mermaid
erDiagram
    USER ||--|| WALLET : owns
    USER ||--o{ RECHARGE_TRANSACTION : creates
    USER ||--o{ CONSULTATION_SESSION : requests
    USER ||--o{ CONSULTATION_SESSION : provides
    CONSULTATION_SESSION ||--o{ BILLING_RECORD : contains

    USER {
        uuid id PK
        string username UK
        string email
        string role
    }

    WALLET {
        uuid id PK
        uuid user_id FK,UK
        decimal balance
        datetime updated_at
    }

    RECHARGE_TRANSACTION {
        uuid id PK
        uuid user_id FK
        decimal amount
        string reference UK
        string status
        datetime created_at
        datetime completed_at
    }

    CONSULTATION_SESSION {
        uuid id PK
        uuid user_id FK
        uuid provider_id FK
        string status
        decimal per_minute_cost
        datetime started_at
        datetime ended_at
        unsigned_int billed_minutes
        decimal total_amount
        string ended_by
        string ending_reason
    }

    BILLING_RECORD {
        uuid id PK
        uuid session_id FK
        unsigned_int minute_number
        decimal amount
        datetime created_at
    }
```

### Important constraints

- `WALLET.user_id` is unique, so each user has one wallet.
- `RECHARGE_TRANSACTION.reference` is unique for callback idempotency.
- `(CONSULTATION_SESSION.user_id)` is unique while the session is `in_progress`.
- `(BILLING_RECORD.session_id, minute_number)` is unique to prevent duplicate billing.
