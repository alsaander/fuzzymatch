<p align="center">
  <h1 align="center">FuzzyMatch Pro</h1>
  <p align="center">Sanctions & PEP Screening Engine</p>
  <p align="center">
    <a href="#quick-start">Quick Start</a> ·
    <a href="#installation">Installation</a> ·
    <a href="#usage">Usage</a> ·
    <a href="#contributing">Contributing</a> ·
    <a href="#license">License</a>
  </p>
  <p align="center">
    <img src="https://img.shields.io/badge/python-3.13%2B-blue" alt="Python 3.13+">
    <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License">
    <img src="https://img.shields.io/badge/OpenAPI-3.1-purple" alt="OpenAPI 3.1">
  </p>
</p>

FuzzyMatch Pro is a deterministic, audit-grade sanctions and PEP (Politically Exposed Person) screening engine. It ingests data from global sanctions lists (OFAC, UN, EU, UK, SECO, OpenSanctions), normalises names across scripts (Latin, Cyrillic, Arabic), computes a multi-algorithm composite similarity score, and produces fully attributable audit records. Designed for KYC/AML compliance workflows.

**Key capabilities:**
- Screens a name against 19,000+ reference entries in under 50ms using a two-pass blocking strategy
- Runs without external dependencies in dev mode (in-memory store)
- Ingests from 6 source formats (XML, CSV, NDJSON) with automatic retry and backoff
- Provides an interactive 4-panel analyst dashboard at `/dashboard`
- Produces tamper-evident audit records with SHA-256 checksums
- Enforces append-only storage for regulatory compliance

---

## Quick Start

```bash
# 1. Clone and enter the repository
git clone https://github.com/your-username/fuzzymatch-pro.git
cd fuzzymatch-pro

# 2. Create a virtual environment and install dependencies
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 3. Download real OFAC data (optional — uses seed entries otherwise)
curl -o sdn.xml https://www.treasury.gov/ofac/downloads/sdn.xml
python3 -c "
from app.ingestion.parser import parse_sdn_xml
import json
publish_date, count, entries = parse_sdn_xml('sdn.xml')
with open('data/sdn_entries.json', 'w') as f:
    json.dump(entries, f)
print(f'Saved {count} OFAC entries')
"

# 4. Start the server (dev mode, no dependencies needed)
FMP_DEV_MODE=true uvicorn app.main:app --reload

# 5. Open the dashboard at http://localhost:8000/dashboard
#    Or submit a screening via curl:
curl -s http://localhost:8000/api/v1/screen \
  -H "Authorization: Bearer fmp-dashboard-token" \
  -H "Content-Type: application/json" \
  -d '{
    "subject":{"full_name":"Vladimir Putin"},
    "client_ref":"TEST-001",
    "screening_config":{"lists":["OFAC_SDN"]}
  }' | python3 -m json.tool
```

---

## Table of Contents

- [Quick Start](#quick-start)
- [Installation](#installation)
- [Usage](#usage)
- [Architecture](#architecture)
- [API Reference](#api-reference)
- [Configuration](#configuration)
- [Contributing](#contributing)
- [License](#license)

---

## Installation

### Prerequisites

- **Python 3.13+**
- **PostgreSQL 16** (production mode only; dev mode uses in-memory store)
- **Redis 7** (production mode only; dev mode uses in-memory store)

### Step-by-Step

**1. Clone the repository:**

```bash
git clone https://github.com/your-username/fuzzymatch-pro.git
cd fuzzymatch-pro
```

**2. Create a virtual environment:**

```bash
python3 -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scripts\activate   # Windows
```

**3. Install dependencies:**

```bash
pip install -r requirements.txt
```

**4. Configure environment variables:**

```bash
cp .env.example .env
# Edit .env with your preferred editor
```

The default `.env` file works out of the box for development mode. In production, set `FMP_DEV_MODE=false` and configure your PostgreSQL and Redis connection strings.

**5. Set up the database (production mode only):**

```bash
psql -U fuzzymatch -d fuzzymatch -f migrations/001_initial_schema.sql
psql -U fuzzymatch -d fuzzymatch -f migrations/002_ingestion_log.sql
```

**6. Start the server:**

```bash
# Dev mode (in-memory — no database required)
FMP_DEV_MODE=true uvicorn app.main:app --reload

# Production mode (PostgreSQL + Redis required)
FMP_DEV_MODE=false uvicorn app.main:app
```

The API is available at `http://localhost:8000`. Interactive API docs at `http://localhost:8000/docs`.

---

## Usage

### Screening a Subject

```bash
curl -X POST http://localhost:8000/api/v1/screen \
  -H "Authorization: Bearer fmp-dashboard-token" \
  -H "Content-Type: application/json" \
  -d '{
    "subject": {
      "full_name": "Viktor Bout",
      "date_of_birth": "1967-01-13",
      "nationality": "RU"
    },
    "client_ref": "ACME-ONBOARD-001",
    "screening_config": {
      "lists": ["OFAC_SDN", "UN_CONSOLIDATED", "EU_CONSOLIDATED"],
      "include_aliases": true,
      "include_phonetic": true
    }
  }'
```

Example response (abbreviated):

```json
{
  "request_id": "550e8400-e29b-41d4-a716-446655440000",
  "overall_disposition": "MANUAL_REVIEW",
  "matches": [
    {
      "entry_id": "OFAC-SDN-6695",
      "matched_name": "BOUT, Viktor",
      "final_score": 84.20,
      "effective_score": 87.20,
      "tier": "MANUAL_REVIEW",
      "score_breakdown": {
        "jaro_winkler": 87.50,
        "levenshtein": 51.85,
        "phonetic": 100.0,
        "phonetic_keys_matched": ["BKT"],
        "bonuses": [
          {"rule": "NATIONALITY_MATCH", "delta": 3.0},
          {"rule": "TOKEN_SUPERSET", "delta": 5.0}
        ]
      }
    }
  ],
  "audit_id": "aud-9f3e2a1c-b7d4-4e8f-9c6a-3b2d1e0f8c7a"
}
```

### Using the Dashboard

Open `http://localhost:8000/dashboard` in a browser. The four-panel workstation lets you:

1. **Panel 1** — Enter subject name, DOB, nationality, and select lists to screen
2. **Panel 2** — Review ranked match results with score bars and tier badges
3. **Panel 3** — Inspect the score breakdown, character-level diff, and record decisions
4. **Panel 4** — View the audit trail of all actions taken during the session

### Triggering Data Ingestion

```bash
# Run all sources
curl -X POST http://localhost:8000/api/v1/admin/ingest \
  -H "Authorization: Bearer your-admin-key"

# Run specific sources
curl -X POST http://localhost:8000/api/v1/admin/ingest \
  -H "Authorization: Bearer your-admin-key" \
  -H "Content-Type: application/json" \
  -d '{"lists": ["OFAC_SDN", "UN_CONSOLIDATED"]}'

# Check job status
curl http://localhost:8000/api/v1/admin/ingest/{job_id} \
  -H "Authorization: Bearer your-admin-key"
```

### Running the Ingestion CLI

```bash
python -m app.ingestion.runner
```

---

## Architecture

### Algorithmic Ensemble

The scoring engine computes a composite similarity score from three independent string-matching algorithms:

| Algorithm | Weight | Role |
|-----------|--------|------|
| Jaro-Winkler Similarity | 40% | Sensitive to character transpositions common in transliteration (e.g. `Muammar` ↔ `Moamer`) |
| Normalised Levenshtein Distance | 30% | Edit-distance normalised by length. Catches insertions/deletions (e.g. `Aleksandrovich` ↔ `Alexandrovich`) |
| Double Metaphone Phonetic Match | 30% | Binary (100 or 0). Catches homophones (e.g. `Smith` ↔ `Smythe`) |

**Score modifiers:**

| Modifier | Delta | Condition |
|----------|-------|-----------|
| DOB Match | +8.0 | Exact date-of-birth match |
| Nationality Match | +3.0 | ISO-3166-1 alpha-2 match |
| Token Superset | +5.0 | One token set is a subset of the other |
| OFAC Adjustment | −3.0 | Converted to `+3.0` at effective score for OFAC_SDN entries |

**Tiers:**

| Tier | Score Range | Meaning |
|------|-------------|---------|
| `AUTO_BLOCK` | ≥ 95 | Halt onboarding |
| `MANUAL_REVIEW` | 80–94 | Analyst must decide |
| `CLEAR` | < 80 | No material match |

### Two-Pass Blocking Strategy

Before scoring, a pre-filtering step reduces the candidate set from thousands to ≤500 entries using two independent indices:

1. **Redis token index** — `token:{normalised_token} → Set{entry_id}`. Union across all input tokens yields initial candidates.
2. **PostgreSQL GIN index** — `(normalized_data -> 'phonetic_keys') ?| :input_keys` catches phonetically similar but lexicographically distant names.

The two sets are unioned, deduplicated, and only the resulting candidates enter the scoring loop.

### Data Flow

```
                  OFAC · UN · EU · UK · SECO · OpenSanctions
                              │ HTTPS (retry ×3)
                              ▼
                      Ingestion Pipeline
                    (parse → normalize → upsert)
                              │
                    ┌─────────┴─────────┐
                    ▼                   ▼
            PostgreSQL 16            Redis 7
         sanctions_entries      token:{tok} → Set<id>
         list_metadata
         ingestion_log
                    │                   │
                    └──────┬────────────┘
                           ▼
                    FastAPI / v1/screen
                      → normalize input
                      → blocking (Redis ∪ PG GIN)
                      → scoring (< 500 candidates)
                      → audit log (append-only)
                      → response + tier
                           │
                           ▼
                   Analyst Dashboard
                   (4-panel HTML/JS UI)
```

---

## API Reference

### `POST /api/v1/screen`

Submit a subject for screening.

**Request body:**

```json
{
  "request_id": "uuid-v4",
  "client_ref": "YOUR-REF-001",
  "submitted_at": "2026-06-13T09:45:00Z",
  "subject": {
    "type": "INDIVIDUAL",
    "full_name": "Vladimir Petrov",
    "names": {
      "given": "Vladimir",
      "family": "Petrov",
      "aliases": ["Vlad Petrov"]
    },
    "date_of_birth": "1972-04-15",
    "nationality": "RU"
  },
  "screening_config": {
    "lists": ["OFAC_SDN", "EU_CONSOLIDATED"],
    "threshold_override": null,
    "include_phonetic": true,
    "include_aliases": true
  }
}
```

**Response codes:**

| Code | Meaning |
|------|---------|
| 200 | Screening complete |
| 400 | Invalid payload |
| 401 | Missing or invalid authentication |
| 422 | Semantically invalid (e.g. unknown list ID) |
| 503 | Reference database unreachable |

### `GET /api/v1/audit/{audit_id}`

Retrieve a previously recorded screening audit record.

### `GET /api/v1/lists`

Return metadata for all currently loaded reference lists.

### `POST /api/v1/admin/ingest`

Trigger manual ingestion. Requires admin authentication.

### `GET /api/v1/admin/ingest/{job_id}`

Poll the status of an ingestion job.

---

## Configuration

All configuration is via environment variables with the `FMP_` prefix, loaded from `.env` if present.

| Variable | Default | Description |
|----------|---------|-------------|
| `FMP_DEV_MODE` | `true` | Use in-memory DevStore (no external deps) |
| `FMP_DB_DSN` | `postgresql+asyncpg://fuzzymatch:fuzzymatch@localhost:5432/fuzzymatch` | PostgreSQL connection string |
| `FMP_REDIS_DSN` | `redis://localhost:6379/0` | Redis connection string |
| `FMP_JWT_SECRET` | `change-me-in-production` | JWT signing key — change before production |
| `FMP_PII_ENCRYPTION_KEY` | `change-me-in-production-must-be-32-bytes!` | PII encryption key — change before production |
| `FMP_PII_ENCRYPTION_SALT` | (auto-generated) | Salt for PII key derivation |
| `FMP_CORS_ORIGINS` | `*` | Comma-separated allowed CORS origins |
| `FMP_ADMIN_API_KEY` | (empty) | Bearer token for admin endpoints |
| `FMP_INGESTION_SCHEDULE_HOUR` | `2` | Hour (UTC) for daily ingestion |
| `FMP_INGESTION_SCHEDULE_MINUTE` | `0` | Minute (UTC) for daily ingestion |
| `FMP_ENGINE_VERSION` | `fmp-1.0.0` | Version string embedded in audit records |
| `API_BASE_URL` | `http://localhost:8000` | Dashboard API base URL |
| `DASHBOARD_AUTH_TOKEN` | `fmp-dashboard-token` | Token used by the dashboard |
| `OPENSANCTIONS_API_KEY` | (empty) | Key for OpenSanctions (leave empty to disable) |

---

## Project Structure

```
app/
├── api/            — FastAPI routes, auth, middleware
├── audit/          — PII encryption, audit logging
├── db/             — Database clients and dev store
├── engine/         — Normalizer, scorer, blocking, weights
├── ingestion/      — Source ingesters (OFAC, UN, EU, UK, SECO, OpenSanctions)
├── routers/        — Admin API endpoints
├── schemas/        — Pydantic request/response models
├── config.py       — Pydantic Settings
└── main.py         — FastAPI application entry point

migrations/         — PostgreSQL schema DDL
static/             — Dashboard HTML/CSS/JS
data/               — Pre-serialised reference entries
```

---

## Deterministic Test Cases

| Input | Top Match | Expected Tier | Notes |
|-------|-----------|---------------|-------|
| `Viktor Bout` | OFAC-SDN-6695 (BOUT, Viktor) | `MANUAL_REVIEW` | Final 84.2 / Effective 87.2 |
| `Moamer Kadhafi` | OFAC-SDN-10002 (QADDAFI, Muammar) | `MANUAL_REVIEW` | Cyrillic/Arabic transliteration variance |
| `Bout, Viktor` | OFAC-SDN-6695 (BOUT, Viktor) | `MANUAL_REVIEW` | Permutation-invariant (reversed name) |
| `John Smith` | EU-CONS-20001 (JOHN SMITH) | `MANUAL_REVIEW` | Exact match on EU list; no OFAC adjustment |
| `Vladimir Putin` | OFAC-SDN-35096 (PUTIN, Vladimir Vladimirovich) | `MANUAL_REVIEW` | 130 matches returned, top at 86.7 |

---

## Contributing

Contributions are welcome. Please follow these guidelines:

1. **Open an issue first** to discuss proposed changes before submitting a PR.
2. **Maintain the existing code style** — no type ignores, no bare `except` clauses, no unused imports.
3. **Add or update test cases** for any new functionality. Tests should assert exact score values to prevent regressions.
4. **Update the README** if your change adds or modifies a configuration variable, API endpoint, or ingestion source.
5. **Commit messages** should follow conventional commits (`feat:`, `fix:`, `docs:`, `refactor:`, etc.).

### Development Setup

```bash
source .venv/bin/activate
pip install -r requirements.txt
FMP_DEV_MODE=true uvicorn app.main:app --reload
```

### Running Tests

```bash
# TODO: test suite is being built
# Expected: pytest tests/
```

---

## License

MIT License

Copyright (c) 2026 FuzzyMatch Pro Contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

---

## Acknowledgments

- [OFAC](https://www.treasury.gov/ofac/downloads/sdn.xml) for the SDN data feed
- [OpenSanctions](https://www.opensanctions.org/) for the aggregated sanctions and PEP dataset
- [Jellyfish](https://github.com/jamesturk/jellyfish) for the string comparison primitives
- [Tabler Icons](https://tabler-icons.io/) for the dashboard icon set
