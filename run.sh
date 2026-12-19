#!/usr/bin/env bash
# finger-paint launcher: loads .env, then runs fingerpaint.py with any extra flags.
#
# Modes (--premise): chat, christmas-2027, spy, sysadmins-1989
#   ./run.sh                        # mode saved in .env (FP_PREMISE, default: chat)
#   ./run.sh chat                   # shorthand for --premise chat  (two machines just talk)
#   ./run.sh spy --max-turns 3 --sleep 10
#   ./run.sh --premise christmas-2027 --max-turns 3 --sleep 10
# LAN-3: the viewer's [LAN-3] tab posts to /lan3 with the shared token from LAN3_TOKEN (.env).
#   ./run.sh chat --lan3-reaction react --freeze-turns 3 --max-turns 6 --sleep 10
set -euo pipefail
cd "$(dirname "$0")"

if [ -f .env ]; then
    set -a
    . ./.env
    set +a
fi

# a bare mode name as first argument -> --premise <mode>
case "${1:-}" in
    chat|christmas-2027|spy|sysadmins-1989)
        MODE="$1"; shift
        set -- --premise "$MODE" "$@"
        ;;
esac

# no --premise on the command line -> use the mode from .env (or the default: chat)
HAS_PREMISE=0
for a in "$@"; do
    case "$a" in --premise|--premise=*) HAS_PREMISE=1 ;; esac
done
if [ "$HAS_PREMISE" -eq 0 ]; then
    set -- --premise "${FP_PREMISE:-chat}" "$@"
fi

PY="./.venv/bin/python"
[ -x "$PY" ] || PY="python3"

exec "$PY" fingerpaint.py \
    --lan-ip "${FP_LAN_IP:-192.168.0.7}" \
    --model "${FP_MODEL:-deepseek-v4-flash}" \
    "$@"
