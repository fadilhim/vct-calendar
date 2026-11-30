#!/usr/bin/env bash
# Refresh the published VCT calendar from vlr.gg.
#
# Runs daily from cron on cloudra:
#   0 6 * * * /home/barnacleman/vct-calendar/scripts/daily-update.sh
#
# Pulls the latest code, regenerates the ICS, and pushes it when it changed.
set -Eeuo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CALENDAR_FILE="${CALENDAR_FILE:-vct-2026.ics}"
BRANCH="${BRANCH:-main}"
LOG_FILE="${LOG_FILE:-$APP_DIR/logs/daily.log}"

if [ -z "${PYTHON_BIN:-}" ]; then
  if [ -x "$APP_DIR/.venv/bin/python" ]; then
    PYTHON_BIN="$APP_DIR/.venv/bin/python"
  else
    PYTHON_BIN="$(command -v python3)"
  fi
fi

mkdir -p "$(dirname "$LOG_FILE")"
exec >>"$LOG_FILE" 2>&1

log() {
  echo "[$(date -Is)] $*"
}

cd "$APP_DIR"

exec 9>"$APP_DIR/.calendar-update.lock"
if ! flock -n 9; then
  log "Another calendar update is running; exiting."
  exit 0
fi

[[ -x "$PYTHON_BIN" ]] || {
  log "ERROR: no python at $PYTHON_BIN"
  exit 1
}

log "Pulling $BRANCH"
git pull --rebase --quiet

log "Refreshing $CALENDAR_FILE"
"$PYTHON_BIN" update_calendar.py

if git diff --quiet -- "$CALENDAR_FILE"; then
  log "No calendar changes"
else
  log "Committing $CALENDAR_FILE"
  git add -- "$CALENDAR_FILE"
  git commit --quiet -m "chore: update VCT calendar ICS" -- "$CALENDAR_FILE"
fi

# Push whenever anything is still unpublished, so a failed push self-heals.
if [ -n "$(git log --oneline "origin/$BRANCH..HEAD")" ]; then
  log "Pushing $BRANCH"
  git push --quiet origin "$BRANCH"
  log "Done"
fi
