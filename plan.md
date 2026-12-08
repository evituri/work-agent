# Implementation plan: AI planning and sourcing for renovations (PoC)

Background: [docs/context.md](docs/context.md). Market validation is parked in
[docs/validation.md](docs/validation.md); this file covers implementation only.

## 1. What we build

A web app where a client describes a renovation to an AI agent, and the agent writes and
maintains one document per work package, with the order of work and the gaps between packages. Invited
contractors read the package document, ask questions and leave an indicative price; the deal itself is
made directly, by phone. Croatian UI and AI output.

### Features

| Area | Behaviour |
|---|---|
| Language | Croatian default, English second locale. UI, AI chat, documents, PDFs, emails. EUR. |
| Vertical | Not hard-coded, and **no templates**: any kind of work (bathroom, built-in closet, …) works the same way. The agent's knowledge comes from its instructions (`backend/prompts/`) and optional knowledge files (`backend/knowledge/`, empty at first). |
| Client intake | Chat with the agent, photo upload, dimensions typed in. AI disclosure always visible. |
| Project panel | Next to the chat, filled by the agent: key facts, each with a source tag (measured / estimated from photos / stated by client), open questions, and the list of work packages. Code stops a photo estimate from replacing the client's value. |
| Work package documents | One markdown document per work package ("Keramičarski radovi", "Ugradbeni ormar"), written and edited by the agent like a `plan.md`: scope, not included, quantities with source tags, condition, materials and who buys them, timeline, open questions. The agent edits by replacing exact text, so client edits survive. PDF export. |
| Document editing | The client edits in a rich-text editor whenever the agent is not working. Every save and every agent answer that changed a document is a new version; invited contractors are notified (M3). |
| Multi-work plan | The agent writes the order of work and the gaps between packages (who removes the tiles, who patches the wall) into the documents and asks the client to assign each gap. No rules engine. |
| Risk flags | The agent's instructions make it flag wet-room waterproofing, load-bearing walls, asbestos (by building age) and permits as "professional assessment needed". |
| Contractor portal | Magic-link login. View the document of each package they are invited to, ask questions, leave a quote. |
| Contractor profile | A settings tab, shown only to contractors: free-text description of what they do, area they work in, phone. Shown to the admin when inviting and to the client next to the contractor's quote. Later, a contractor-side agent could use it to combine packages a contractor does together (tiling and plumbing) into one document. |
| Q&A loop | Agent answers contractor questions from the documents or asks the client, grouping questions; answers create a new document version. Contractor text is untrusted input and never changes a document without client confirmation. Every question is logged. |
| Quotes (informational) | Per package: an optional indicative price in EUR, a note and an earliest start date. The client sees them listed per package with the contractor's profile and phone. No comparison view, no accepting, nothing binding; client and contractor agree by phone. Per project, the client chooses whether invited contractors see the client's phone number. |
| Notifications | In-app (chat window + unread badge) plus short email nudges (section 4). |
| Admin | Projects, packages, contractor list with profiles, manual invitation of up to 3 contractors per package, question log. |
| Accounts | One users table with roles; contractors are created by the admin; one email can be both client and contractor. |
| Whitelist | The admin keeps a list of email addresses; only those can create an account. Existing accounts are not affected by removal. |
| Bot protection | Login/registration form protected by Cloudflare Turnstile (free captcha service) and a rate limit per email address. |

### Not in this PoC

WhatsApp/SMS/Viber, automatic matching, contractor-side AI agent, negotiation, structured
line-item quotes and quote comparison, room-scan import, scheduling and replanning,
agreed-facts ledger, payments/escrow/reviews, workflow engine, native mobile apps, trade
templates, any deployment beyond local Docker.

## 2. Architecture

### Repository

One monorepo, local only, no git for now; `docker compose up` starts everything.

```
/
├── docker-compose.shared.yml  # db, backend, frontend: what every environment shares
├── docker-compose.dev.yml     # development only: Mailpit, test keys, ports, live reload
├── .env                   # COMPOSE_FILE, so `docker compose up` = shared + dev
├── backend/               # FastAPI app
│   ├── app/
│   │   ├── api/           # routers
│   │   ├── domain/        # projects, panel, packages and versions, quotes, profiles
│   │   ├── agents/        # intake, Q&A
│   │   ├── llm/           # provider interface + adapters (only place an AI SDK is imported)
│   │   ├── notifications/
│   │   └── storage/       # photo storage behind an interface
│   ├── prompts/           # the agent's instructions (markdown), provider-neutral
│   ├── knowledge/         # optional knowledge files for the agent (markdown), empty at first
│   ├── migrations/        # Alembic
│   └── tests/             # in the dev image only, not in prod
│       ├── integration/   # acceptance, test-writer agent
│       ├── unit/          # developer agent
│       ├── llm-mock/      # fake AI server
│       └── fixtures/llm/  # AI scenario files, test-writer agent
├── frontend/              # Next.js app
│   ├── messages/          # hr.json, en.json
│   └── tests/             # component tests, developer agent
├── e2e/                   # Playwright smoke tests (whole app), test-writer agent
├── docker-compose.test.yml  # test stack
├── test.sh                # ./test.sh [backend|frontend|e2e]
└── docs/
    └── contract.md        # written by Claude per milestone
```

### Backend

- Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 + Alembic, PostgreSQL 17, uv for dependencies.
  Everything runs in containers, so nothing beyond Docker is needed on the host.
- Long model calls run as background tasks with a status row in Postgres. No Redis or queue service.
- Photos on a Docker volume behind a storage interface. HEIC converted to JPEG.
- Auth owned by the backend: email magic link, httpOnly session cookie. Next.js proxies `/api`
  to the backend so the browser sees one origin.
- PDF export with WeasyPrint from HTML templates.

### Frontend

- Next.js (App Router), TypeScript, pnpm.
- Tailwind CSS + shadcn/ui (Radix-based). Widely used in Next.js repos, and components are plain
  source files in the repo, which AI agents edit reliably.
- next-intl; Croatian default. All UI strings in `messages/hr.json` / `messages/en.json`.
- Typed API client generated from FastAPI's OpenAPI schema (openapi-typescript), so a backend
  change that breaks the frontend fails the TypeScript build.
- Chat streams over SSE; the unread badge polls every 30 seconds.

### Libraries: we write glue, not infrastructure

Rule for the agents (checked by the reviewer): if an established, maintained library does the
job, use it. Own code is only glue and business logic. The contract follows each library's own
endpoints, flows and error codes instead of inventing ours.

| Need | Library |
|---|---|
| Web framework, validation, config | FastAPI, Pydantic v2, pydantic-settings |
| ORM and migrations | SQLAlchemy 2 (async, asyncpg), Alembic |
| Auth: magic-link login, sessions, roles, whitelist | Own small module (~200 lines of flow) on standard pieces: `secrets` (stdlib) for tokens and session IDs, only token hashes stored, sessions in a database table with an httpOnly cookie. Later: `pyotp` for authenticator-app codes, `pwdlib` if passwords are ever added. |
| Bot protection | Cloudflare Turnstile: `@marsidev/react-turnstile` widget, one documented `siteverify` call in the backend |
| Rate limiting | `limits` (the library behind slowapi) |
| Email | `fastapi-mail` + Jinja2 templates (login and app emails) |
| Command line (`create-admin`, `create-user`) | Typer |
| AI | `anthropic` SDK, behind our `LLMProvider` interface |
| PDF | WeasyPrint, from markdown via markdown-it-py (HTML switched off) |
| Rich-text editor (saves markdown) | Tiptap, with its Markdown support |
| Images, HEIC from iPhones | Pillow + pillow-heif |
| Frontend UI | Next.js, Tailwind CSS, shadcn/ui, lucide icons, sonner (toasts) |
| Frontend translations | next-intl |
| Forms and validation | react-hook-form + zod |
| Server data in the frontend | TanStack Query |
| Typed API client | openapi-typescript + openapi-fetch |
| Backend tests | pytest, pytest-asyncio, httpx, time-machine (time travel, instead of our own clock) |
| Frontend tests | Vitest, Testing Library, MSW |
| Browser tests | Playwright |

### AI model: Claude now, swappable later

The app depends on its own interface; the provider is chosen by configuration and injected with
FastAPI's dependency injection.

```python
class LLMProvider(Protocol):
    async def chat(self, messages: list[Message], tools: list[ToolSpec], system: str) -> ChatResult: ...
    def stream_chat(self, messages: list[Message], tools: list[ToolSpec], system: str) -> AsyncIterator[ChatEvent]: ...
    async def structured(self, messages: list[Message], schema: type[BaseModel], system: str) -> BaseModel: ...
```

- `Message`, `ToolSpec`, `ChatResult` are our own Pydantic types (text, images, tool calls);
  adapters translate to and from each vendor's format.
- Adapter: `ClaudeProvider` (Anthropic Python SDK, Claude Opus 5.5). In tests it talks to the
  fake AI server in `backend/tests/llm-mock/` instead of Anthropic, via `ANTHROPIC_BASE_URL`; the app
  doesn't know the difference.
- `LLM_PROVIDER` and model name come from environment variables, per agent if needed.
- **No API key, and no credentials in our code.** The adapter creates the SDK client with no
  arguments (`AsyncAnthropic()`); the SDK finds credentials itself, from the environment:
  - *Development:* you run `ant auth login` once on the host; the login is stored in
    `~/.config/anthropic/`, which Docker Compose mounts into the backend container.
    The login expires eventually; then run `ant auth login` again.
  - *Production:* a personal login is meant for your own machine, not for servers. Production
    uses Workload Identity Federation: the server proves its identity to Anthropic and gets
    short-lived tokens for a service account. It is configured only with environment variables
    (`ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID`, `ANTHROPIC_IDENTITY_TOKEN_FILE`),
    which the same `AsyncAnthropic()` call picks up. **Moving to production changes deployment
    configuration, not code.**
  - Never put `ANTHROPIC_API_KEY` in Compose files or `.env`, not even empty: an empty value
    still overrides the login.
  - Claude through AWS Bedrock or Google Vertex would be a different client class: a few lines in
    the Claude adapter, nothing outside it.
- Rules: no vendor SDK import outside `app/llm/adapters/`; the agent loop is our code; prompts
  are vendor-neutral files; every model output is validated by our schemas before it is saved.
- Running against the real model is manual (dev use and a few spot checks); the automated
  suite never needs a login.

## 3. How it gets built: tests first, then developer and reviewer agents

### Test layers

| Layer | Tool | Written by | What it proves |
|---|---|---|---|
| Backend integration (main acceptance suite) | pytest + httpx against the FastAPI app, real Postgres, Mailpit and the fake AI server | Test-writer agent, from your test cases | Business rules: documents, versions, edits, locking, Q&A, permissions, notifications |
| Frontend component | Vitest + Testing Library, API mocked with MSW | Developer agent | Pages and forms behave correctly |
| Smoke (end to end) | Playwright, a few happy paths per milestone | Test-writer agent, from your test cases | Frontend and backend fit together in a real browser |
| Unit | pytest / Vitest | Developer agent | Internal logic |

Tests find elements by `data-testid` and accessible role, and run in Croatian. The API returns
codes, not translated text, so backend tests do not depend on the language.

### Contract, and no test code in the app

- Claude writes [docs/contract.md](docs/contract.md) per milestone: pages and URLs,
  `data-testid` names, API endpoints and schemas, scenario file format, test helpers, and a
  draft list of test cases in plain language. You edit and approve the test cases; you write no code.
- Tests sit on top of the app, in `backend/tests/`, `frontend/tests/` and `e2e/`. The app code has
  no test endpoints, test mode or fakes. Tests run inside the normal containers (dev image);
  the production image leaves them out.
  Tests read real emails from Mailpit, answer AI calls with the fake AI server, and move time
  with `time-machine` in backend tests.

### Agent loop (per milestone)

Three agent roles, so the agent that builds the app never writes the tests it is judged by.

**Step 1: tests, before any app code for the milestone**
1. The test-writer agent turns each approved test case into a test (and AI scenario files),
   named after the case's title (case IDs stay in the contract, not in code or file names).
2. The reviewer agent checks each test against its case: every "Then" is checked, nothing is
   weakened, nothing is added that the case does not say.
3. The tests are run and must fail for the expected reason (the feature is missing), not
   because of a bug in the test.
4. The tests are then locked for the milestone.

**Step 2: build until green**
1. The developer agent implements, writes component and unit tests, and runs every suite in Docker.
2. The reviewer agent reads the changes against this plan, the contract and the house rules
   (vendor SDK only in adapters, no hard-coded UI strings, no test code outside the test folders),
   runs the tests itself and returns findings.
3. The developer agent fixes; repeat.
4. Stop when every test passes and the reviewer has no blocking findings, after 8 rounds, or
   after 2 rounds without progress. Claude then reports what is done and what is blocking.

Rules:
- The developer agent never edits locked tests or scenario files. If it believes one is wrong,
  it stops; the reviewer decides whether the test misreads your case (the test-writer fixes it)
  or your case is unclear (you are asked).
- Without git, Claude copies the project to a snapshot folder before each round, so the
  reviewer can diff against it and a bad round can be rolled back.

## 4. Notifications

- A `notifications` table: recipient, type, link, read/unread.
- In the app: events appear as system messages in the chat window and as an unread badge.
- Email: only when someone outside the app has to act (contractor invited, question for the
  client, document changed, new quote, client replied). Croatian, one magic link to the right screen,
  at most one email per person every ~15 minutes.
- Mailpit catches all email (there is no real email provider in the PoC).

## 5. Milestones

| # | Milestone | Done when |
|---|---|---|
| M0 | Skeleton: Docker Compose, db + migrations, auth (magic link), whitelist, bot protection, roles, i18n, `LLMProvider` + Claude adapter, fake AI server, test stack and `test.sh` | All M0 test cases pass |
| M1 | Projects, intake chat, photos, project panel, work package documents written by the agent, client editing with versions, PDF, agent instructions and knowledge files | Your M1 tests pass |
| M2 | Order of work, gaps between packages and their assignment by the client, risk flags; all written by the agent into the documents | Your M2 tests pass |
| M3 | Contractor profile tab, admin invitations, contractor portal, Q&A loop, informational quotes, notifications | Your M3 tests pass |

## 6. Decisions

### Answered

| Question | Answer |
|---|---|
| Contract before tests | Yes, `docs/contract.md` per milestone |
| Tests up front or per milestone | Per milestone |
| Who writes AI scenario files | Test-writer agent, from the "AI" line of your test cases |
| Loop limit | 8 rounds, stop after 2 rounds without progress |
| Git | None for now; local only, single developer |
| Document editing | Client edits the package documents in a rich-text editor, except while the agent is working |
| Quotes | Informational only; the deal is made by phone |
| Templates | None. Work packages are markdown documents the agent writes; guidance lives in `backend/prompts/` and optional `backend/knowledge/` files |
| Accounts | Roles on one users table; admin creates contractors; contractors get a profile tab |
| Where it runs | Local Docker only |
| Model auth | Anthropic Console login (`ant auth login`) in development, Workload Identity Federation in production; same code |
| Test layers | As in section 3: backend integration + a few browser smoke tests |
| Who writes tests | You write test cases in plain language in the contract; the test-writer agent writes the code |
| Client phone | The client chooses per project whether invited contractors see their phone |

| Auth | Own small module on standard pieces (see Libraries); SuperTokens, Better Auth and fastapi-users considered and rejected as too heavy or a poor fit |
