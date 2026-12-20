#!/usr/bin/env bash
# finger-paint setup - asks for the DeepSeek API key and a couple of settings,
# writes .env (chmod 600, gitignored) and installs the two python packages into .venv.
set -euo pipefail
cd "$(dirname "$0")"

ENV_FILE=".env"
OLD_KEY="${DEEPSEEK_API_KEY:-}"
OLD_IP=""
OLD_MODEL=""
OLD_PREMISE=""
OLD_TOKEN=""
if [ -f "$ENV_FILE" ]; then
    OLD_IP="$(sed -n 's/^export FP_LAN_IP=//p' "$ENV_FILE" | tail -n 1 | tr -d "'\"")"
    OLD_MODEL="$(sed -n 's/^export FP_MODEL=//p' "$ENV_FILE" | tail -n 1 | tr -d "'\"")"
    OLD_PREMISE="$(sed -n 's/^export FP_PREMISE=//p' "$ENV_FILE" | tail -n 1 | tr -d "'\"")"
    OLD_TOKEN="$(sed -n 's/^export LAN3_TOKEN=//p' "$ENV_FILE" | tail -n 1 | tr -d "'\"")"
    if [ -z "$OLD_KEY" ]; then
        OLD_KEY="$(sed -n 's/^export DEEPSEEK_API_KEY=//p' "$ENV_FILE" | tail -n 1 | tr -d "'\"")"
    fi
fi
if [ -z "$OLD_IP" ]; then
    OLD_IP="127.0.0.1"
fi
[ -n "$OLD_MODEL" ] || OLD_MODEL="auto"
[ -n "$OLD_PREMISE" ] || OLD_PREMISE="chat"

echo "finger-paint setup"
echo

# --- API key (never echoed) -------------------------------------------------
if [ -n "$OLD_KEY" ]; then
    printf 'API: (Enter keeps the saved key, or paste a new one, hidden): '
else
    printf 'API: '
fi
stty -echo 2>/dev/null || true
IFS= read -r API_KEY || true
stty echo 2>/dev/null || true
printf '\n'
[ -n "$API_KEY" ] || API_KEY="$OLD_KEY"
if [ -z "$API_KEY" ]; then
    echo "no API key given - nothing written."
    exit 1
fi

# --- LAN IP for the viewer ---------------------------------------------------
printf 'Viewer bind IP (127.0.0.1 = local only; use a LAN IP to expose it on the LAN) [%s]: ' "$OLD_IP"
read -r LAN_IP
[ -n "$LAN_IP" ] || LAN_IP="$OLD_IP"

# --- model -------------------------------------------------------------------
printf 'Model (auto = pick from /models, preferring deepseek-flash) [%s]: ' "$OLD_MODEL"
read -r MODEL
[ -n "$MODEL" ] || MODEL="$OLD_MODEL"

# --- mode (premise) ----------------------------------------------------------
while :; do
    printf 'Mode (chat, christmas-2027, spy, sysadmins-1989) [%s]: ' "$OLD_PREMISE"
    read -r PREMISE || PREMISE=""
    [ -n "$PREMISE" ] || PREMISE="$OLD_PREMISE"
    case "$PREMISE" in
        chat|christmas-2027|spy|sysadmins-1989) break ;;
        *) echo "pick one of: chat, christmas-2027, spy, sysadmins-1989" ;;
    esac
done

# --- LAN-3 chat token (shared secret the LAN-3 tab sends as X-LAN3-Token) ----
if [ -n "$OLD_TOKEN" ]; then
    printf 'LAN-3 chat token (Enter keeps the saved one): '
else
    printf 'LAN-3 chat token (Enter generates one): '
fi
read -r LAN3_TOKEN_IN || LAN3_TOKEN_IN=""
[ -n "$LAN3_TOKEN_IN" ] || LAN3_TOKEN_IN="$OLD_TOKEN"
if [ -z "$LAN3_TOKEN_IN" ]; then
    LAN3_TOKEN_IN="$(python3 -c 'import secrets; print(secrets.token_hex(16))' 2>/dev/null || true)"
    [ -n "$LAN3_TOKEN_IN" ] || LAN3_TOKEN_IN="$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')"
fi

# --- write .env atomically, readable only by you -----------------------------
umask 077
{
    echo "# finger-paint settings, written by setup.sh. gitignored - do not commit."
    printf 'export DEEPSEEK_API_KEY=%q\n' "$API_KEY"
    printf 'export FP_LAN_IP=%q\n' "$LAN_IP"
    printf 'export FP_MODEL=%q\n' "$MODEL"
    printf 'export FP_PREMISE=%q\n' "$PREMISE"
    printf 'export LAN3_TOKEN=%q\n' "$LAN3_TOKEN_IN"
} > "$ENV_FILE.tmp"
mv "$ENV_FILE.tmp" "$ENV_FILE"
chmod 600 "$ENV_FILE"

# --- python packages in .venv ------------------------------------------------
if [ ! -x .venv/bin/python ] || ! .venv/bin/python -c 'import openai, requests' >/dev/null 2>&1; then
    echo
    echo "installing python packages into .venv ..."
    if python3 -m venv .venv >/dev/null 2>&1; then
        :
    else
        # systems without ensurepip (Debian without python3-venv): bootstrap pip by hand
        rm -rf .venv
        python3 -m venv --without-pip .venv
        curl -fsSL https://bootstrap.pypa.io/get-pip.py -o .venv/get-pip.py
        .venv/bin/python .venv/get-pip.py --no-warn-script-location -q >/dev/null
        rm -f .venv/get-pip.py
    fi
    .venv/bin/pip install -q --disable-pip-version-check -r requirements.txt
fi

echo
echo "saved $ENV_FILE (chmod 600). Next:"
echo "  ./run.sh chat --max-turns 3 --sleep 10      # short test run, mode $PREMISE"
echo "  ./run.sh                                    # full run: mode $PREMISE, 30 turns, 120s sleep"
echo "  ./run.sh christmas-2027                     # other modes: chat, christmas-2027, spy, sysadmins-1989"
echo "viewer: http://$LAN_IP:3333/  (LIVE + LAN-3 tabs; started by run.sh)"
echo "LAN-3 tab token: $LAN3_TOKEN_IN  (sent as X-LAN3-Token; the page asks for it once)"
if [ -d "$HOME/Desktop" ]; then
    printf '%s' "$LAN3_TOKEN_IN" > "$HOME/Desktop/lan3-token.txt" 2>/dev/null && chmod 600 "$HOME/Desktop/lan3-token.txt" || true
    echo "LAN-3 token also saved to ~/Desktop/lan3-token.txt (paste it into the LAN-3 tab)"
fi
unset API_KEY OLD_KEY LAN3_TOKEN_IN
