#!/usr/bin/env bash
# Connects n8n to PartsPilot in one go:
#  1. signs in to PartsPilot (which must be running: `make start`) and creates an n8n API key
#  2. writes N8N_PARTSPILOT_API_KEY, N8N_WEBHOOK_TOKEN and the Gmail settings into .env
#  3. recreates the n8n container and imports + publishes the workflows
# Usage: make n8n-connect
set -euo pipefail
cd "$(dirname "$0")/.."

API="${PARTSPILOT_LOCAL_URL:-http://localhost:8000}/api/v1"
[ -f .env ] || cp .env.example .env

set_env() {  # set_env KEY VALUE  (adds or replaces KEY=VALUE in .env)
  python3 - "$1" "$2" <<'PY'
import re, sys
key, value = sys.argv[1], sys.argv[2]
lines = open('.env').read().splitlines()
pat = re.compile(r'^\s*' + re.escape(key) + r'\s*=')
for i, line in enumerate(lines):
    if pat.match(line):
        lines[i] = f'{key}={value}'
        break
else:
    lines.append(f'{key}={value}')
open('.env', 'w').write('\n'.join(lines) + '\n')
PY
}
get_env() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- || true; }
json_field() { python3 -c "import sys, json; print(json.load(sys.stdin).get('$1', ''))"; }

echo "== Step 1/3: PartsPilot API key for n8n"
if ! curl -sf "$API/health" >/dev/null; then
  echo "PartsPilot is not running. Start it in another Terminal tab with:  make start"
  echo "then run:  make n8n-connect"
  exit 1
fi
read -r -p "PartsPilot reviewer email: " PP_EMAIL
read -r -s -p "PartsPilot password: " PP_PASS; echo
LOGIN_BODY=$(python3 -c 'import json,sys; print(json.dumps({"email": sys.argv[1], "password": sys.argv[2]}))' "$PP_EMAIL" "$PP_PASS")
TOKEN=$(curl -s -X POST "$API/auth/login" -H 'Content-Type: application/json' -d "$LOGIN_BODY" | json_field access_token)
if [ -z "$TOKEN" ]; then
  echo "Sign-in failed. Check the email/password, or sign up first at http://localhost:8000/signup"
  exit 1
fi
KEY=$(curl -s -X POST "$API/integrations/api-keys" -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"name":"n8n"}' | json_field key)
if [ -z "$KEY" ]; then echo "Could not create an API key."; exit 1; fi
set_env N8N_PARTSPILOT_API_KEY "$KEY"
echo "API key created and saved to .env (reviews from the n8n form will belong to $PP_EMAIL)."

echo "== Step 2/3: notification and Gmail settings"
[ -n "$(get_env N8N_WEBHOOK_TOKEN)" ] || set_env N8N_WEBHOOK_TOKEN "$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
[ -n "$(get_env N8N_WEBHOOK_URL)" ] || set_env N8N_WEBHOOK_URL "http://localhost:5678/webhook/partspilot-events"
[ -n "$(get_env APP_BASE_URL)" ] || set_env APP_BASE_URL "http://localhost:8000"
CUR_GMAIL=$(get_env GMAIL_ADDRESS)
read -r -p "Gmail address for student emails [${CUR_GMAIL:-press Enter to skip}]: " G_ADDR
G_ADDR=${G_ADDR:-$CUR_GMAIL}
if [ -n "$G_ADDR" ] && [ "$G_ADDR" != "demo@example.com" ]; then
  read -r -s -p "Gmail App Password (16 letters, from myaccount.google.com/apppasswords; Enter to keep current): " G_PASS; echo
  G_PASS=${G_PASS// /}
  set_env GMAIL_ADDRESS "$G_ADDR"
  [ -z "$G_PASS" ] || set_env GMAIL_APP_PASSWORD "$G_PASS"
fi
if [ -z "$(get_env GMAIL_ADDRESS)" ] || [ -z "$(get_env GMAIL_APP_PASSWORD)" ]; then
  # n8n needs the credential to exist, or the email nodes fail; emails just won't send.
  set_env GMAIL_ADDRESS "demo@example.com"
  set_env GMAIL_APP_PASSWORD "not-configured"
  echo "No Gmail set: using a placeholder. The form and reviews work; emails to students won't send."
fi

echo "== Step 3/3: recreate n8n and import the workflows"
docker rm -f partspilot-n8n >/dev/null 2>&1 || true
make n8n-setup

echo
echo "Done. Last step: restart PartsPilot so it uses the new settings."
echo "  In the Terminal tab running 'make start': press Ctrl+C, then run  make start"
echo "Then submit the form: http://localhost:5678/form/partspilot-submit"
