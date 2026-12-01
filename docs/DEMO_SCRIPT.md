# Demo script (3–5 minutes)

**Before the demo:** Docker Desktop running, `make start` (and `make n8n` if showing n8n), signed in, Gemini key set.
Have one finished review of `bad_bom_arduino_project` ready, in case the network is slow.

| Time | Show | Say |
|---|---|---|
| 0:00 | Sign-in page | "Reviewing a project submission means cloning, building, testing, reading the README and checking the parts list by hand. PartsPilot is an agent that does that work and lets the reviewer decide what gets posted." |
| 0:30 | n8n form `localhost:5678/form/partspilot-submit` (or *New review*) | Submit `sample://readme_claims_project` or a real GitHub repo. "Students can submit through an n8n form; reviewers can also paste a link." |
| 0:50 | Review page, neon pipeline lighting up | "The agent clones it, takes an inventory, plans which checks apply, extracts the README's claims, builds and tests it in a sandbox with no network." |
| 1:30 | *Agent timeline* tab | Point at a retry or a diagnosis. "Every decision is logged. When something fails it decides whether it's the project's fault, retries another way, or flags an environment problem." |
| 2:00 | *Findings* tab | "Each finding carries evidence. Verified means a log, a test or a code search proves it; Suggested is the model's judgement." Open *Evidence* on one. |
| 2:30 | `bad_bom_arduino_project` → *BOM vs code* | "It compares the parts list with the firmware both ways and catches the PWM pin documented as 9 but coded as 5." |
| 3:00 | Approve one, edit one, drop one → *Approve review* | "Nothing is posted until I approve. I can edit or drop findings and override the verdict." |
| 3:30 | *GitHub issues* tab / Publish (on a test repo) and the email | "Approved findings become GitHub issues plus a review note; n8n emails the student." |
| 4:00 | `evaluation/results/latest.md` | "On 12 labelled repositories covering normal, edge and failure cases, it matched the human reviewer: precision X%, recall Y%, every finding backed by evidence." |
| 4:30 | Wrap-up | Limitations (firmware tests need hardware, public repos only) and what you'd improve. |

Failure case to show if asked: submit `https://github.com/octocat/this-repo-does-not-exist` → clear "private or does not exist" message, review marked failed, can be re-run.
