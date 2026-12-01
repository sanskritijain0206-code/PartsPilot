# Sandboxes

Hardened Docker images that PartsPilot uses to build and test submitted repositories.
Build them once with `make docker-build-runners`.

| Image | Used for | Contents |
|---|---|---|
| `partspilot-runner-python` | Python projects | Python 3.11, pytest, coverage |
| `partspilot-runner-node` | JavaScript / TypeScript projects | Node 20, npm, jest, vitest, mocha |
| `partspilot-runner-embedded` | PlatformIO and Arduino firmware | PlatformIO Core, arduino-cli |

## Execution rules (enforced in `backend/app/sandbox/runner.py`)

- Repository code is copied into an ephemeral Docker volume; no host folder is ever mounted.
- Build and test commands run with `network_mode="none"` (no internet, no LAN).
- Read-only root filesystem, non-root user (uid 1000), all Linux capabilities dropped, `no-new-privileges`.
- Limits: 2 CPUs, 2 GB RAM, 100 processes, 120 s per command (configurable in `.env`).
- Containers and volumes are always deleted afterwards.
- **Dependency setup step (optional):** when a project needs its declared dependencies
  (`pip install -r requirements.txt`, `npm ci`, `pio pkg install`), they are installed in a separate
  container that has network access but the same hardening and no secrets. The build/test command
  then runs offline. Disable this with `SANDBOX_ALLOW_DEPENDENCY_INSTALL=false`.
