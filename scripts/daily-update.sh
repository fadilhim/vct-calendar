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
PYTHON_BIN="${PYTHON_BIN:-$APP_DIR/.venv/bin/python}"
LOG_FILE="${LOG_FILE:-$APP_DIR/logs/daily.log}"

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
  log "ERROR: no python at $PYTHON_BIN, run: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
  exit 1
}

log "Pulling $BRANCH"
git pull --ff-only --quiet

log "Refreshing $CALENDAR_FILE"
"$PYTHON_BIN" update_calendar.py

if git diff --quiet -- "$CALENDAR_FILE"; then
  log "No calendar changes"
  exit 0
fi

log "Committing and pushing $CALENDAR_FILE"
git add -- "$CALENDAR_FILE"
git commit --quiet -m "chore: update VCT calendar ICS" -- "$CALENDAR_FILE"
git push --quiet origin "$BRANCH"
log "Done"
