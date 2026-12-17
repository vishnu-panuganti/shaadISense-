# ShaadiSense 3D

Winter-aware, constraint-aware wedding seating optimisation. This repository is being built as a four-day hackathon project with a local-first workflow; AWS wiring is scheduled for Day 4.

## Current status: Day 2 complete

Delivered in Day 1:

- React + Vite + TypeScript + Tailwind + Zustand + React Three Fiber scaffold.
- Fixed winter banquet venue template with 40 tables (408 total seats, 150 accessible seats, 4 near-door tables).
- CSV upload normalisation with required-column checks, aliases, missing-value detection, invalid RSVP detection, invalid guardian references, duplicate guest IDs, boolean parsing, and a validation preview payload.
- Synthetic 400-guest dataset plus infeasibility fixtures.
- Domain models for guests, tables, plans, assignments, proposed moves, venues and validation results.
- **Single source of constraint rules** in `backend/src/domain/constraints.py`: 7 hard constraints and 5 weighted soft preferences.
- Independent full-plan validator in `backend/src/domain/validator.py`.
- Storage interface with local in-memory adapter, ready to be replaced by DynamoDB/S3 on Day 4.
- Upload handler scaffold using the storage interface.
- 25 passing backend tests and a clean production frontend build.

Delivered in Day 2:

- Assignment-unit builder: mandatory guardian bundles, isolated wheelchair units, splittable family units and keep-apart aware partitioning.
- Priority greedy allocation using the shared hard constraint evaluators on partial plans.
- Time-bounded local search using hard-valid single moves and swaps; soft score is measured before and after.
- Infeasibility detection with explicit explanations for over-capacity, insufficient accessible seats, missing guardians and keep-apart conflicts.
- Rule-derived per-guest placement explanations.
- Local `generate_plan` handler that optimises, independently validates, persists and returns plan/validation/metrics.
- 35 passing backend tests, including the 400-guest plan with zero hard violations and both infeasible fixtures.

## Repository layout

```text
frontend/                 React + Vite app
  src/app/                Screens (added in later stages)
  src/components/         UI components (added in later stages)
  src/scene/              React Three Fiber venue scene scaffold
  src/store/              Zustand state
  src/types/              Shared TypeScript types

backend/                  Python domain + handlers
  src/domain/             Models, constraints, validator, optimiser, explainer, normaliser, venue loader
  src/handlers/           Lambda handler scaffolds (pure functions for now)
  src/adapters/           Storage interface + local adapter + API schemas
  tests/                  Pytest suite and CSV fixtures

data/                     Fixed venue JSON + 400-guest synthetic CSV
```

## Run locally

### Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest
```

If PowerShell blocks activation, skip activation and call the venv Python directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest
```

`.venv/` is ignored by git, so it stays local to this machine.

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Production build check:

```powershell
npm run build
```

## CSV format

Required columns:

```text
guest_id,name,family_id,rsvp,guest_type
```

Optional columns:

```text
guardian_id,accessibility_requirement,friend_group,keep_apart_group,seating_preference
```

Accepted values:

- `rsvp`: `confirmed`, `declined`, `pending` (aliases such as `yes`, `no`, `maybe` are supported).
- `guest_type`: `elderly`, `adult`, `child` (aliases such as `senior`, `kid` are supported).
- `accessibility_requirement`: `true/false`, `yes/no`, `1/0`.
- `seating_preference`: `warm`, `away_from_door`, `accessible`, `with_family`, `with_friends`, or `table:T09`.

See `data/sample_guests_400.csv` for a labelled synthetic example. No real customer data is used.

## Constraint rules

All rules live in `backend/src/domain/constraints.py` and return a `ConstraintResult` with `ok`, `code`, `message`, `affected` and `details`.

### Hard constraints

- `assignment_reference` — assignments reference known guests and tables.
- `unique_assignment` — every confirmed guest has exactly one table.
- `rsvp_eligibility` — declined/pending guests never occupy seats.
- `table_capacity` — no table exceeds its capacity.
- `accessibility` — wheelchair-required guests only at accessible tables.
- `keep_apart` — keep-apart guests must sit at separate tables.
- `child_guardian` — children with guardians sit at the guardian's table.

### Soft preferences (0-100 weighted score)

- Elderly warmth (30): high warmth score, away from doors.
- Family grouping (25).
- Friend grouping (15).
- Warm table fairness (15).
- Preference satisfaction (15).

Soft scores never override hard constraints.

## Test fixtures

- `backend/tests/data/sample_guests_400.csv` — 400 labelled synthetic guests, 350 confirmed, 32 accessibility-required in total (29 confirmed), multiple families, children/guardians, friend groups and keep-apart pairs including `G005` (Rakesh) and `G006` (Mohan).
- `backend/tests/data/infeasible_accessibility.csv` — 160 wheelchair-required guests, more than the 150 accessible seats.
- `backend/tests/data/infeasible_capacity.csv` — 450 confirmed guests, more than the 408 total seats.
- `backend/tests/data/invalid_guests.csv` — duplicates, invalid RSVP, invalid boolean, bad guardian reference and unsupported preference.

Regenerate fixtures with:

```powershell
backend\.venv\Scripts\python.exe backend\tests\data\generate_synthetic_guests.py
```

## Next stages

- Day 3: top-down 3D planner, drag/drop validation, undo/redo, RSVP stability-aware re-optimisation.
- Day 4: Amplify + API Gateway + Lambda + DynamoDB + S3, end-to-end deployment and demo.
