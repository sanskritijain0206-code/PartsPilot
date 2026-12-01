#!/bin/sh
# Imports the PartsPilot workflows (and the Gmail SMTP credential, if configured) into n8n and publishes them.
# Run with:  make n8n-setup     (runs this inside the n8n Docker container)
set -e
WF_DIR="${WF_DIR:-/partspilot/workflows}"

if [ -n "$GMAIL_ADDRESS" ] && [ -n "$GMAIL_APP_PASSWORD" ]; then
  CREDS=$(mktemp)
  cat > "$CREDS" <<JSON
[{"id": "PPgmailSmtp00001", "name": "Gmail (PartsPilot)", "type": "smtp",
  "data": {"user": "$GMAIL_ADDRESS", "password": "$GMAIL_APP_PASSWORD",
           "host": "${SMTP_HOST:-smtp.gmail.com}", "port": ${SMTP_PORT:-465}, "secure": ${SMTP_SECURE:-true}}}]
JSON
  n8n import:credentials --input="$CREDS"
  rm -f "$CREDS"
  echo "Imported the Gmail SMTP credential."
else
  echo "GMAIL_ADDRESS / GMAIL_APP_PASSWORD not set: skipping the email credential (emails won't send)."
fi

n8n import:workflow --separate --input="$WF_DIR"
n8n publish:workflow --id=PPintakeForm0001
n8n publish:workflow --id=PPnotifyEvents01
echo "Workflows imported and published. Restart n8n to activate them (make n8n-restart)."
