# Renovation planning PoC

Plan: [plan.md](plan.md). Contract (pages, API, test ids): [docs/contract.md](docs/contract.md) and,
for projects, chat and work packages, [docs/contract-m1.md](docs/contract-m1.md). Look and feel:
[docs/design.md](docs/design.md).

## Development

1. Log in to Anthropic on the host, for the AI features: `ant auth login` (see [Claude](#claude)).
   The app also runs without it; then only AI calls fail.
2. `docker compose up --build -V`. The `-V` matters when dependencies changed: the frontend keeps
   `node_modules` in a volume, and without `-V` it keeps the old one instead of the new image's.
3. Create the first admin: `docker compose exec backend python -m app.cli create-admin you@example.com`
4. Open http://localhost:3000 and log in with that address. The login email arrives in Mailpit.

| What | Where |
|---|---|
| App | http://localhost:3000 (Croatian at `/hr`, English at `/en`) |
| API docs | http://localhost:8000/api/docs |
| Emails (Mailpit) | http://localhost:8025 |
| Postgres | `localhost:5433`, user/password/db `app` |

Other commands (run inside the backend container):

- `python -m app.cli create-user ana@example.com --roles contractor,client --locale hr --name "Ana"`
- `alembic upgrade head` (in development also run automatically when the backend starts)
- `python -m app.cli export-openapi /app/openapi.json`, then copy it to `frontend/openapi.json`
  and run `pnpm gen:api` in `frontend/` to regenerate the typed API client.

## The agent's instructions and knowledge

- `backend/prompts/intake.md`: what the intake agent does (in English): what to ask, how to split the
  work into packages, the headings of a package document, source tags next to quantities, and writing
  in the project's language. Edit it like any text file; the next chat message uses it.
- `backend/knowledge/` (setting `KNOWLEDGE_DIR`, default `/app/knowledge`): optional knowledge files.
  Every `*.md` in it is added to the agent's instructions, in file-name order. It ships empty.

Every request to the model also carries the project's current facts, open questions and the latest
text of every work package, so the agent always works on the client's latest edits.

## Environments and Compose files

| File | What it holds |
|---|---|
| `docker-compose.shared.yml` | What every environment shares: db, backend, frontend, and settings that never differ. No mail catcher, keys, secrets, published ports or source mounts. |
| `docker-compose.dev.yml` | Development only: Mailpit, Cloudflare's test captcha keys, a fixed session secret, the Anthropic login folder, published ports, source code mounted with live reload. |
| `docker-compose.test.yml` | The test stack, used only by `./test.sh` (see [Tests](#tests)). |
| `.env` | `COMPOSE_FILE` and `COMPOSE_PROJECT_NAME`, so a plain `docker compose up` means shared + dev, as project `work-agent`. No secrets. |

A production file comes with production hosting. Settings that differ between environments
(environment name, frontend URL, mail server, sender, secrets, keys) have no default in the
app, so a missing setting stops the backend instead of silently using a development value.

The backend Dockerfile has two targets: `dev` (the app, test tools and tests; used by
development and tests) and `prod` (the app only).

## Email: Mailpit

[Mailpit](https://mailpit.axllent.org/) is a fake mail server for development and tests. It
accepts every email the app sends and delivers nothing; you read them in its web page at
http://localhost:8025. That is where login links arrive in development.

It exists only in `docker-compose.dev.yml` and in the test stack (which has its own). In
production the backend gets a real mail service (SMTP) through `SMTP_HOST`, `SMTP_PORT` and
`MAIL_FROM`; which one is decided with hosting.

## Claude

The backend talks to Claude only through its own `LLMProvider` interface; the Claude adapter
in `backend/app/llm/adapters/` is the only code that imports the Anthropic SDK. Another
provider would be another adapter, chosen with `LLM_PROVIDER`. The model is set with `LLM_MODEL`.

**No API key, anywhere.** The adapter creates the SDK client with no arguments and the SDK finds
the credentials itself:

- **Development:** run `ant auth login` once on the host. The login is stored in
  `~/.config/anthropic`, which the dev stack mounts into the backend container. When it
  expires, run `ant auth login` again.
  Run it (or `mkdir -p ~/.config/anthropic`) before the first `docker compose up`. Otherwise
  Docker creates that folder owned by root, and you need `sudo chown "$USER": ~/.config/anthropic`
  before you can log in.
- **Tests:** never call Claude (see [the fake AI server](#the-fake-ai-server)), so they need no login.
- **Production:** Workload Identity Federation: the server proves its identity to Anthropic and
  gets short-lived tokens. It is configured with environment variables only; no code changes.

Never put `ANTHROPIC_API_KEY` in a Compose file or `.env`, not even empty: an empty value still
overrides the login.

## Tests

```bash
./test.sh                       # all suites; exit code 0 only if all pass
./test.sh backend|frontend|e2e  # one suite
./test.sh backend -k login      # extra arguments go to pytest / vitest / Playwright
```

| Folder | What | Written by |
|---|---|---|
| `backend/tests/integration/` | Acceptance tests through the API, one per test case in the contract | Test-writer agent (locked) |
| `backend/tests/unit/` | Developer's own backend tests | Developer agent |
| `frontend/tests/` | Component tests (Vitest, Testing Library, MSW) | Developer agent |
| `e2e/` | A few browser tests of the whole app (Playwright) | Test-writer agent (locked) |
| `backend/tests/llm-mock/`, `backend/tests/fixtures/llm/` | The fake AI server and its scripted answers | Test-writer agent (locked) |

The app code (`backend/app/`, `frontend/src/`) contains no test code: no test endpoints, no
test mode, no fakes. Tests use the app through its API, pages, emails and CLI.

### How a run works

`./test.sh` starts a separate stack, Compose project `work-agent-test` (shared file plus
`docker-compose.test.yml`), next to your dev stack without touching it:

- **Empty database every run** (kept in memory), its own Mailpit, and the fake AI server.
- **Nothing published on the host**, so it never clashes with the dev stack's ports.
- **Tests run in the normal containers:** `python -m pytest` in `backend` (the tests load the
  app in-process, which is how they can move the clock), and the type check, lint and
  `pnpm test` in `frontend`. Only the browser tests have their own `e2e` container, because
  Playwright needs its browsers.
- **The frontend is a production build** (`next build && next start`), as users would get it.
- **Tests run one at a time**, because they share one database, mailbox and fake AI.
- **Clean-up:** at the end, whatever the result, the stack is removed together with the images
  it built (`work-agent-test-*`). Docker's build cache stays, so the next run rebuilds quickly.
- **Internet access is needed:** the backend checks captcha tokens with Cloudflare, also in tests.

### The fake AI server

Automated tests cannot use the real Claude: it words its answers differently every time, every
call costs money, and it needs a login. So the test stack points the backend's Anthropic SDK at
`llm-mock` (with `ANTHROPIC_BASE_URL`), a small server that speaks the same API and answers from
scripted conversations in `backend/tests/fixtures/llm/*.yaml`. A test picks a script with
`use_scenario("small_bathroom")`. The app does not know the difference.

It is only for tests. In development you use the real Claude through your login.

## Docker images

| Images | What they are |
|---|---|
| `work-agent-backend`, `work-agent-frontend` | The dev stack, built by `docker compose up --build`. |
| `postgres:17`, `axllent/mailpit:v1.34`, `node:22-bookworm-slim` | Base images for the dev stack and the tests; downloaded again if removed. |
| `work-agent-test-*` | The test stack; exist only while `./test.sh` runs. |
