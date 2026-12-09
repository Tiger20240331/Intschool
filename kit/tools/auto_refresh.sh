#!/bin/bash
# Radar auto-refresh — once per working day, about ten minutes after DeepSeek Harness
# has been opened, while the Mac is idle.
#
#   bash tools/auto_refresh.sh            # obey all the guards (this is what launchd runs)
#   bash tools/auto_refresh.sh --force    # refresh now, ignore guards + today's stamp
#   bash tools/auto_refresh.sh --status   # explain what would happen right now
#
# Guards, in order:
#   1. Monday–Friday only
#   2. not already refreshed today
#   3. DeepSeek Harness is running
#   4. it has been open for at least 10 minutes
#   5. the user has been idle for 2 minutes (waived once DSH has been open 90 minutes)
#   6. no other collect.py is running, and our own lock is free

set -u
KIT="$(cd "$(dirname "$0")/.." && pwd)"
STAMP="$KIT/data/.auto_refresh_date"
LOG="$KIT/data/auto_refresh.log"
LOCK="$KIT/data/.auto_refresh.lock"
PY=/usr/bin/python3
MODE="${1:-}"

log() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >>"$LOG"; }

if [ "$MODE" = "--status" ]; then
  printf 'weekday      : %s\n' "$(date '+%A')"
  printf 'refreshed on : %s\n' "$(cat "$STAMP" 2>/dev/null || echo never)"
  pid=$(ps -axo pid=,command= | awk '/\/Applications\/DeepSeek Harness\.app\/Contents\/MacOS\/DeepSeek Harness$/{print $1; exit}')
  if [ -n "${pid:-}" ]; then
    up=$(ps -o lstart= -p "$pid" | tr -s ' ')
    started=$(date -j -f "%a %b %d %T %Y" "$up" +%s 2>/dev/null || echo 0)
    printf 'DSH          : running (pid %s, open %s min)\n' "$pid" "$(( ( $(date +%s) - started ) / 60 ))"
  else
    printf 'DSH          : not running\n'
  fi
  printf 'user idle    : %ss\n' "$(ioreg -c IOHIDSystem 2>/dev/null | awk '/HIDIdleTime/ {print int($NF/1000000000); exit}')"
  printf 'report       : %s\n' "$(ls -lt "$KIT"/output/Radar_*.html 2>/dev/null | head -1 | awk '{print $6, $7, $8, $9}')"
  exit 0
fi

[ "$MODE" = "--force" ] || {
  case "$(date +%u)" in 6 | 7) exit 0 ;; esac
  if [ -f "$STAMP" ] && [ "$(cat "$STAMP" 2>/dev/null)" = "$(date +%F)" ]; then exit 0; fi

  pid=$(ps -axo pid=,command= | awk '/\/Applications\/DeepSeek Harness\.app\/Contents\/MacOS\/DeepSeek Harness$/{print $1; exit}')
  [ -z "${pid:-}" ] && exit 0                                    # DSH not open

  up=$(ps -o lstart= -p "$pid" 2>/dev/null | tr -s ' ')
  started=$(date -j -f "%a %b %d %T %Y" "$up" +%s 2>/dev/null || echo 0)
  open_min=$(( ( $(date +%s) - started ) / 60 ))
  [ "$open_min" -lt 10 ] && exit 0                               # less than 10 minutes open

  idle=$(ioreg -c IOHIDSystem 2>/dev/null | awk '/HIDIdleTime/ {print int($NF/1000000000); exit}')
  idle=${idle:-0}
  if [ "$idle" -lt 120 ] && [ "$open_min" -lt 90 ]; then exit 0; fi
}

if pgrep -f "tools/collect.py" >/dev/null 2>&1; then log "skip: a collect is already running"; exit 0; fi
if ! mkdir "$LOCK" 2>/dev/null; then
  if [ -n "$(find "$LOCK" -maxdepth 0 -mmin +45 2>/dev/null)" ]; then rmdir "$LOCK" 2>/dev/null; else exit 0; fi
fi
trap 'rmdir "$LOCK" 2>/dev/null' EXIT

cd "$KIT" || exit 1
log "refresh start${MODE:+ ($MODE)}"
if "$PY" tools/collect.py >>"$LOG" 2>&1 && "$PY" tools/render_radar.py >>"$LOG" 2>&1; then
  printf '%s' "$(date +%F)" >"$STAMP"
  log "refresh done: $(ls -1t output/Radar_*.html | head -1)"
else
  log "refresh FAILED — token expired? see the lines above"
  exit 1
fi
