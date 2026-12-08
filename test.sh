#!/usr/bin/env bash
# Runs the test suites in a separate Docker Compose stack.
#
#   ./test.sh                      all suites; exit code 0 only if all pass
#   ./test.sh backend [args...]    backend unit + integration tests (args go to pytest)
#   ./test.sh frontend [args...]   frontend component tests, type check, lint (args go to vitest)
#   ./test.sh e2e [args...]        Playwright smoke tests (args go to playwright test)
#
# The stack is Compose project "work-agent-test" (docker-compose.shared.yml + docker-compose.test.yml).
# Each suite starts it with an empty database, and it is stopped and removed at the end,
# whatever happens, together with the images it built. Nothing is published on the host;
# development data is never touched.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT=work-agent-test
COMPOSE=(docker compose -p "$PROJECT" --project-directory "$ROOT"
  -f "$ROOT/docker-compose.shared.yml" -f "$ROOT/docker-compose.test.yml" --profile tests)
ADMIN_EMAIL=admin@example.com

log() { printf '\n\033[1m== %s\033[0m\n' "$*" >&2; }

stack_down() {
  # Containers with their anonymous volumes, then networks, then the named volumes this
  # project created (selected by label, so volumes of the development project are never touched).
  "${COMPOSE[@]}" rm --force --stop --volumes >/dev/null 2>&1 || true
  "${COMPOSE[@]}" down --remove-orphans --timeout 10 >/dev/null 2>&1 || true
  local volumes
  volumes="$(docker volume ls -q --filter "label=com.docker.compose.project=$PROJECT" 2>/dev/null || true)"
  if [ -n "$volumes" ]; then
    # shellcheck disable=SC2086
    docker volume rm $volumes >/dev/null 2>&1 || true
  fi
}

show_logs() {
  log "Logs of the test stack (last 200 lines per service)"
  "${COMPOSE[@]}" logs --no-color --tail 200 "$@" >&2 || true
}

# The images this script builds. They are removed at the end of every run; Docker's build cache
# stays, so the next run rebuilds them quickly. Shared base images (postgres, mailpit, node, ...)
# are kept, because the development stack uses them too.
TEST_IMAGES=(work-agent-test-backend work-agent-test-frontend work-agent-test-llm-mock work-agent-test-e2e)

cleanup() {
  log "Stopping and removing the test stack and its images"
  stack_down
  docker image rm --force "${TEST_IMAGES[@]}" >/dev/null 2>&1 || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# Starts the services with an empty database, applies the migrations and creates the first admin.
start_base() {
  stack_down
  "${COMPOSE[@]}" up -d --wait --wait-timeout 180 db mailpit llm-mock || { show_logs db mailpit llm-mock; return 1; }
  log "Applying migrations"
  # Alembic's standard `alembic upgrade head`, in the backend image's working
  # directory (run through the image's Python, like `python -m app.cli`).
  "${COMPOSE[@]}" run --rm --no-deps -T backend python -m alembic upgrade head || return 1
}

suite_backend() {
  log "Backend: building images"
  "${COMPOSE[@]}" build backend llm-mock || return 1
  start_base || return 1
  log "Backend: pytest"
  # The conftest empties the tables and creates the admin before every test.
  "${COMPOSE[@]}" run --rm --no-deps -T backend python -m pytest "$@"
}

suite_frontend() {
  log "Frontend: building image"
  "${COMPOSE[@]}" build frontend || return 1
  log "Frontend: type check, lint, component tests"
  # In the frontend container, with a test NODE_ENV instead of the test stack's production one.
  # shellcheck disable=SC2016
  "${COMPOSE[@]}" run --rm --no-deps -T -e NODE_ENV=test -e CI=1 frontend sh -c '
    set -e
    pnpm exec tsc --noEmit
    pnpm run lint
    pnpm test "$@"
  ' frontend "$@"
}

suite_e2e() {
  log "E2E: building images"
  "${COMPOSE[@]}" build backend frontend llm-mock e2e || return 1
  start_base || return 1
  log "E2E: creating the first admin"
  "${COMPOSE[@]}" run --rm --no-deps -T backend python -m app.cli create-admin "$ADMIN_EMAIL" || return 1
  log "E2E: starting backend and frontend (production build)"
  "${COMPOSE[@]}" up -d --wait --wait-timeout 900 backend frontend || { show_logs backend frontend; return 1; }
  log "E2E: Playwright"
  "${COMPOSE[@]}" run --rm --no-deps -T e2e npx playwright test "$@"
  local rc=$?
  if [ "$rc" -ne 0 ]; then show_logs backend frontend llm-mock; fi
  return "$rc"
}

run_suite() {
  local name="$1"
  shift
  local rc=0
  "suite_$name" "$@" || rc=$?
  stack_down
  if [ "$rc" -eq 0 ]; then log "$name: PASSED"; else log "$name: FAILED (exit code $rc)"; fi
  return "$rc"
}

main() {
  local suite="${1:-all}"
  [ "$#" -gt 0 ] && shift
  case "$suite" in
    backend | frontend | e2e)
      run_suite "$suite" "$@"
      ;;
    all)
      if [ "$#" -gt 0 ]; then
        echo "Extra arguments need a suite: ./test.sh backend|frontend|e2e [args...]" >&2
        return 2
      fi
      local failed=()
      for s in backend frontend e2e; do
        run_suite "$s" || failed+=("$s")
      done
      if [ "${#failed[@]}" -gt 0 ]; then
        log "FAILED suites: ${failed[*]}"
        return 1
      fi
      log "All suites passed"
      ;;
    -h | --help)
      sed -n '2,12p' "${BASH_SOURCE[0]}"
      ;;
    *)
      echo "Unknown suite '$suite'. Use: ./test.sh [backend|frontend|e2e] [args...]" >&2
      return 2
      ;;
  esac
}

main "$@"
