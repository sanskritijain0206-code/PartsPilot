# n8n integration

PartsPilot uses **n8n** for the parts of the workflow that sit *around* the agent:

| Workflow | What it does |
|---|---|
| **PartsPilot - Submission intake** | A public form (`http://localhost:5678/form/partspilot-submit`) where a student enters their name, email and GitHub link. n8n calls the PartsPilot API to start a review. If PartsPilot rejects the link, n8n emails the student the reason. |
| **PartsPilot - Notifications** | PartsPilot sends events to n8n's webhook. n8n checks the shared token, then emails the reviewer when a review is **ready for approval** or **failed**, emails the student with the issue links when the review is **published**, and answers the **test** event from Settings. |

The AI agent itself (planning, tools, retries, verdict) runs in the PartsPilot backend with LangGraph.
n8n never posts anything to GitHub, and it is only told about results after the reviewer approves them.

```mermaid
sequenceDiagram
    participant S as Student
    participant N as n8n
    participant P as PartsPilot (API + LangGraph agent)
    participant R as Reviewer
    S->>N: Fills the submission form
    N->>P: POST /api/v1/reviews (X-API-Key)
    P->>P: Agent clones, builds, tests, checks README + BOM
    P->>N: review.completed (X-PartsPilot-Token)
    N->>R: Email "ready for your approval"
    R->>P: Approves findings and publishes
    P->>N: review.published + issue links
    N->>S: Email with verdict and GitHub issues
```

## Setup (about 10 minutes)

**1. Gmail App Password** (lets n8n send email from your Gmail)
- Turn on 2-Step Verification on your Google account.
- Open https://myaccount.google.com/apppasswords, create a password named "PartsPilot n8n", and copy the 16 characters.

**2. Settings in `.env`** (repository root)
```bash
N8N_WEBHOOK_URL=http://localhost:5678/webhook/partspilot-events
N8N_WEBHOOK_TOKEN=<run: python3 -c "import secrets; print(secrets.token_urlsafe(24))">
APP_BASE_URL=http://localhost:8000
GMAIL_ADDRESS=yourname@gmail.com
GMAIL_APP_PASSWORD=abcd efgh ijkl mnop
N8N_PARTSPILOT_API_KEY=            # filled in step 4
```

**3. Start PartsPilot and n8n**
```bash
make start      # PartsPilot at http://localhost:8000 (leave it running)
make n8n        # in a second terminal: n8n at http://localhost:5678
```
Open http://localhost:5678 and create the n8n owner account (local only).

**4. Create the API key n8n uses**
In PartsPilot: **Settings → n8n integration → Create key**, then copy the key into `.env` as `N8N_PARTSPILOT_API_KEY=...`.

**5. Import the workflows**
```bash
make n8n-setup  # imports the Gmail credential + both workflows, publishes them, restarts n8n
```

**6. Test it**
- PartsPilot: **Settings → n8n integration → Send test email**. You should get "PartsPilot is connected to n8n".
- Open http://localhost:5678/form/partspilot-submit, submit `https://github.com/octocat/Hello-World`
  with your own email, and watch the review appear in PartsPilot, followed by a "ready for your approval" email.

## Troubleshooting

| Problem | Fix |
|---|---|
| Test says "n8n answered HTTP 404" | Run `make n8n-setup` again and check both workflows are **Published** in n8n. |
| Test says "Could not reach n8n" | Is n8n running (`make n8n`)? Is `N8N_WEBHOOK_URL` correct? |
| No email arrives, but the n8n execution shows an error on the email node | Check `GMAIL_ADDRESS` and `GMAIL_APP_PASSWORD`, run `make n8n-setup` again. |
| Form submission email says "Invalid API key" | Create a new key in Settings, update `N8N_PARTSPILOT_API_KEY`, run `make n8n-restart`. |
| Events are ignored | `N8N_WEBHOOK_TOKEN` must be the same for PartsPilot and n8n (both read it from `.env`); restart both after changing it. |

## Security

- n8n authenticates to PartsPilot with an API key that is stored only as a SHA-256 hash and can be deleted at any time.
- PartsPilot signs every event with `N8N_WEBHOOK_TOKEN`; the workflow drops events without the right token.
- Secrets stay in `.env` (git-ignored) and in n8n's encrypted credential store; the workflow files contain none.
