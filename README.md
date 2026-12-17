# Swiggy Squad

Demo prototype for campus group ordering with pooled gate delivery.

## Setup

Requirements: Node.js 20+, pnpm 9+, Python 3.11+.

```sh
cp .env.example .env
pnpm install
python -m venv apps/api/.venv
# activate the virtual environment, then:
pip install -r apps/api/requirements.txt
make dev
```

Open http://localhost:3000. The API is at http://localhost:8000/docs. M1 uses a deterministic mock adapter; no Swiggy credentials or network calls are required.

## Environment

`MCP_MODE=mock|live` selects the adapter (M1 currently implements mock only). `ALLOW_REAL_ORDERS` gates any future live checkout. `LLM_PROVIDER` and `LLM_API_KEY` are reserved for the provider-agnostic parser. `NEXT_PUBLIC_API_URL` points the web app to FastAPI.

## Architecture

`apps/web` is the Next.js App Router frontend. `apps/api` is the FastAPI service and owns domain seed data and the adapter interface. `packages/shared-types` holds TypeScript API/domain contracts. The adapter boundary lets later milestones swap seeded data for MCP-backed calls. The pooled delivery engine is a product simulation and will be labelled as such in Ops.

## Demo recording

Use mock mode, start both apps with `make dev`, and record the local browser at 390px mobile width or desktop. Later milestones add the full timed demo flow and reset controls.

Prototype for Swiggy Food for Thought 2.0; not for public distribution
