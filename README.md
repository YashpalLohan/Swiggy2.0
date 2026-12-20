# Swiggy Squad

Campus group ordering with a shared campus-gate delivery, simulated UPI collection, and a Dineout flow for groups.

> Prototype for Swiggy Food for Thought 2.0; not for public distribution

## Run locally

Requirements: Node.js 20+, pnpm 9+, Python 3.11+.

```powershell
Copy-Item .env.example .env
pnpm install
python -m venv apps/api/.venv
.\apps\api\.venv\Scripts\Activate.ps1
pip install -r apps/api/requirements.txt
npm run dev
```

The same server command is available as `make dev` where GNU Make is installed. The web app runs at http://localhost:3000; FastAPI docs run at http://localhost:8000/docs.

## Deploy the demo

The Vercel app is only the Next.js frontend. The API in `apps/api` must also be running for squad data, table search, and the full demo journey. To deploy it on Render, create a Blueprint from this repository using `render.yaml`. After Render finishes, copy the API URL (for example, `https://swiggy-squad-api.onrender.com`) into the Vercel project's **Settings → Environment Variables** as `NEXT_PUBLIC_API_URL`, with no trailing slash, then redeploy the frontend. The Render blueprint allows requests from `https://swiggy20-eight.vercel.app`; update its `WEB_ORIGINS` value if the Vercel domain changes. Keep `MCP_MODE=mock` for the network-free demo.

`MCP_MODE=mock` is the default. The entire demo works on localhost in mock mode and makes no Swiggy network calls. The mock adapter supplies the campus, four students, nearby restaurants and menus.

## Demo recording

1. Open http://localhost:3000 at a 390px mobile viewport.
2. Use **Demo mode · OFF** to run the complete scripted journey: member cravings, one cart, simulated UPI collection, two squads joining the Gate B pool, checkout, delivery tracking, a Dineout booking, and Ops.
3. The run time-lapses pool and rider events, then opens Ops with **Behind the scenes · MCP calls** already open. Close the drawer to see the dashboard; use **Reset demo** to run it again.
4. Demo traces are local mock-adapter calls. Discovered live tool schemas are not called, and pool batching, UPI, checkout, and tracking are simulated locally.

## Planning tools

- **Impact** (`/impact`) recalculates monthly orders, GMV, rider economics, fee savings, contribution margin, and payback from adjustable assumptions. Export the scenario as CSV or a slide-ready PNG. Model formulas are expandable on the page; defaults come from `apps/api/app/config.py` and `.env`.
- **Research** (`/research`) maps uploaded CSV columns or loads the bundled `SAMPLE DATA` file. Survey rows, the column map, and the editable key insight are stored in browser local storage; no external services are called.
- **Rider** (`/rider`) and **Restaurant** (`/restaurant`) are live stakeholder views of the shared Gate B batch. Use the header role switcher to move between Student, Captain, Rider, Restaurant, and Swiggy Ops.
- Intent parsing supports English and Roman-script Hindi/Hinglish through a local deterministic fallback. The **Understood as** chips can be edited before saving; 31 parser phrases are kept in the API fixture file.
- Use **Pitch mode** for the eight-step narration banner. Arrow keys move between steps; **Clean mode** hides MCP/demo development controls. Captions live in `apps/web/content/pitch-steps.ts`.
- Closing a pool below the configured minimum switches it to a solo/small drop and recomputes member fees. Captains can exclude unpaid members after the window closes; changed item/fee shares reset payment only for affected members. Checkout is idempotent per pool.
- Pilot lifecycle events are written to SQLite and summarized in Ops. Their payload contract is in [`docs/events.md`](docs/events.md).

Pool batching is simulated by this app's aggregator. Swiggy MCP does not provide pooled campus deliveries. Fee and rider figures in Ops are labelled assumptions.

## Environment

| Variable | Purpose |
| --- | --- |
| `MCP_MODE` | `mock` or `live`; mock is the default |
| `MCP_ACCESS_TOKEN` | Optional server-side bearer token for a live session; leave empty to use the UI OAuth flow |
| `MCP_REDIRECT_URI` | Local OAuth callback, default `http://localhost:8000/api/mcp/auth/callback`; this exact URI may need Swiggy allowlisting |
| `ALLOW_REAL_ORDERS` | Defaults to `false`; live Dineout booking is blocked unless explicitly set to `true` |
| `LLM_PROVIDER`, `LLM_API_KEY` | Optional provider name and secret for structured intent parsing; without them the deterministic rules parser is used |
| `LLM_BASE_URL`, `LLM_MODEL` | Optional OpenAI-compatible chat-completions endpoint and model name for the selected provider |
| `DATABASE_URL` | SQLModel database URL; default `sqlite:///./swiggy_squad.db` |
| `SOLO_DELIVERY_FEE` | Assumed solo delivery fee in rupees, default 35 |
| `POOLED_DELIVERY_FEE` | Assumed pooled fee per drop in rupees, default 20 |
| `PLATFORM_FEE` | Assumed platform fee shared by the squad cart in rupees, default 5 |
| `RIDER_COST_PER_DROP` | Assumed rider cost per drop in rupees, default 45 |
| `AVG_BASKET` | Assumed average basket in rupees, default 250 |

### Switching to live Swiggy MCP

Swiggy Food, Instamart and Dineout are separate MCP servers. With `MCP_MODE=live`, the API initializes each server independently, lists tools available to that signed-in account, and writes discovered schemas to `apps/api/mcp_schemas/{food,instamart,dineout}.json`. Tool arguments are validated against those schemas. The app uses the official Streamable HTTP JSON-RPC transport and logs each call in the MCP drawer.

Click **Connect live** to begin OAuth 2.1 PKCE. The callback URI must match exactly and may require allowlisting by Swiggy. OAuth tokens remain server-side in process memory and are never written to disk or committed. A 401 asks for re-authentication; the header offers **Switch to mock** for the current step. Restart the API after changing `.env` values.

Read-only tools include Food restaurant search/menu/address/cart reads and Dineout restaurant/slot search. The live Dineout booking action requires the user to confirm the selected restaurant, time and party size, and is blocked until `ALLOW_REAL_ORDERS=true`. Food live checkout is not enabled in this prototype; the showcased checkout and tracking journey is simulated.

## Tests

```powershell
pytest -q
pnpm --filter @swiggy-squad/web exec tsc --noEmit
pnpm --filter @swiggy-squad/web build
npm run test:e2e
```

The Playwright happy path runs at 390px and covers timed intents, restaurant choice, fee split, pool payment gate, tracking, table booking and Ops.

## Architecture

- `apps/web` is a mobile-first Next.js App Router UI with squad room, agent proposal, split cart, gate pool, tracking, Dineout table booking, Ops and MCP call drawer.
- `apps/api` is a FastAPI service with SSE streams for pool and rider updates. `McpAdapter` separates `MockMcpAdapter` from `LiveMcpAdapter`. The live adapter discovers per-user tools and validates calls with JSON Schema; OAuth PKCE and token state stay in the API process.
- `apps/api/app/logic` contains schema-validated structured intent parsing with one retry and deterministic fallback, group-fit ranking, exact rupee fee allocation, the pool state machine, and mock Dineout search/booking.
- `apps/api/app/db.py` stores campus and order lifecycle events in SQLite through SQLModel. Runtime state is deliberately seeded for the local demo.
- `packages/shared-types` contains frontend domain contracts.
- Gate pooling is an app-owned simulator keyed by restaurant, gate and time window; it is not represented as a Swiggy MCP capability.

## Local-only use

This prototype is intended to run locally. Do not deploy it publicly or commit `.env` files or tokens.
