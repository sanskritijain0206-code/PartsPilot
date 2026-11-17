# Sandboxes

This directory contains hardened Docker sandbox definitions for isolated project builds and test execution.

## Planned Runners
- `python-runner/`: Minimal non-root container with Python 3.10-3.12, pytest, and standard testing harnesses.
- `embedded-runner/`: Toolchains for Arduino CLI, PlatformIO Core, and embedded unit testing.
- `node-runner/`: Node.js 20+ runtime for JavaScript/TypeScript projects.

## Execution Rules
- Sandboxes are launched with `--network none` during compilation and test execution.
- Hard resource caps: 2 CPUs, 2GB RAM, 100 PIDs, 120s timeout.
- Root filesystems are mounted read-only with ephemeral tmpfs storage.
