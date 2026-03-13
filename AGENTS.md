# Repository Guidelines

## Project Structure & Module Organization
This repository is organized as a small monorepo. `frontend/` contains the Next.js 15 app-router UI, with pages under `frontend/app/` and shared API helpers in `frontend/lib/`. `backend/` contains the FastAPI service; keep HTTP routes in `backend/app/api/routes/`, data models in `backend/app/models/`, schemas in `backend/app/schemas/`, and domain logic in `backend/app/services/`. Database bootstrap SQL lives in `postgres/init/`. Use `docker-compose.yml` at the root to run the full stack locally.

## Build, Test, and Development Commands
Prefer the containerized workflow:

- `cp .env.example .env` initializes local configuration.
- `docker compose up --build` starts Postgres, FastAPI, and Next.js together.
- `docker compose logs backend` or `docker compose logs frontend` inspects service output.

For service-level work:

- `cd frontend && npm run dev` starts the UI on port 3000.
- `cd frontend && npm run build` creates a production build.
- `cd frontend && npm run lint` runs Next.js linting.
- `cd backend && uvicorn app.main:app --reload` runs the API on port 8000.

## Coding Style & Naming Conventions
Use 2-space indentation in TypeScript/TSX and 4 spaces in Python. Follow the existing naming patterns: React components and type aliases use `PascalCase`, functions and variables use `camelCase`, Python modules use `snake_case`, and route files are grouped by role, for example `api/routes/professor/exams.py`. Keep service code in the matching domain folder such as `services/grading/` or `services/stt/`.

## Testing Guidelines
No automated test suite is committed in this snapshot. Before opening a PR, run `frontend` linting and smoke-test the main flows through `docker compose up --build`, including `GET /api/health`, exam creation, PDF upload, and question generation. When adding tests, place frontend tests beside the feature or under `frontend/__tests__/`, and mirror backend package structure under `backend/tests/`.

## Commit & Pull Request Guidelines
This checkout does not include `.git` history, so commit conventions could not be verified from prior commits. Use short, imperative subjects and prefer Conventional Commit prefixes such as `feat:`, `fix:`, or `docs:`. PRs should describe the user-visible change, list any required `.env` or API updates, and include screenshots for frontend changes or sample request/response notes for backend changes.

## Configuration Tips
Keep secrets only in `.env`. Set `GEMINI_API_KEY` when testing question generation, and update `NEXT_PUBLIC_API_BASE_URL` or `CORS_ORIGINS` together when changing local ports or hostnames.
