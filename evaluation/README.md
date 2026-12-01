# Evaluation

Implements the evaluation plan from the proposal (section 9): run the real agent on labelled
repositories and compare it with a human reviewer.

```bash
make evaluate                          # all repositories in ground_truth.json (LLM settings from .env)
make evaluate ARGS="--mock"            # heuristic mode only
make evaluate ARGS="--only node_project hanging"
```

Results go to `evaluation/results/latest.md` (tables) and `latest.json` (raw numbers).

## Metrics

| Metric | How it's measured |
|---|---|
| Precision | Agent findings that match a problem the human listed ÷ all agent findings |
| Recall | Human-listed problems the agent found ÷ all human-listed problems |
| Verdict agreement | Agent verdict equals the human verdict |
| Evidence-backed share | Findings that carry evidence (log, test output, code reference); target 100% |
| Diagnosis accuracy | Build and test status match what the human expected (repos with sandbox environment problems are excluded and reported separately) |
| Review time | Wall-clock time per repository; add `human_minutes` to compare with manual review |

## Test set

`ground_truth.json` has 12 repositories with seeded faults covering the proposal's normal, edge
and failure cases: good projects (Python, Node), broken build, failing tests, false README claims,
undeclared dependency, no tests, hanging test, non-English README, BOM mismatches and pins, Arduino
sketch without a BOM, and a corrupted BOM.

### Adding real submissions

Add entries such as:

```json
{
  "repo": "https://github.com/someone/their-project",
  "case": "real",
  "human_verdict": "CONDITIONAL_PASS",
  "human_minutes": 35,
  "expected_build": "SUCCESS",
  "expected_test": "PASSED",
  "expected_findings": [{"id": "no-bom", "keywords": ["Bill of materials", "missing"]}],
  "allowed_findings": []
}
```

Review the repository yourself first (without looking at PartsPilot's output), write down the problems
you'd report, then run `make evaluate`.
