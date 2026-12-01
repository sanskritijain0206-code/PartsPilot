# PartsPilot evaluation results

- **Run:** 2026-12-01 15:20 UTC
- **Reasoning mode:** heuristic (no LLM key)
- **Sandbox time limit:** 60 s per command
- **Repositories:** 12

## Summary

| Metric | Result |
|---|---|
| Precision (findings that were real problems) | **100%** (18 correct, 0 wrong) |
| Recall (real problems that were found) | **100%** (18 of 18) |
| F1 score | 1.00 |
| Verdict agreement with the human reviewer | **100%** |
| Findings backed by evidence | **100%** (target 100%) |
| Findings labelled Verified | 100% |
| Build/test diagnosed correctly | **100%** |
| Repos with sandbox environment problems | 0 (excluded from diagnosis accuracy) |
| Mean agent review time | 49.3 s per repository |

## Per repository

| Repository | Case | Verdict (agent / human) | Build | Tests | Correct | Missed | Wrong | Time |
|---|---|---|---|---|---|---|---|---|
| `good_python_project` | normal | PASS / PASS ✓ | SUCCESS ✓ | PASSED ✓ | 0 | 0 | 0 | 4.0 s |
| `failing_build_project` | failure | FAIL / FAIL ✓ | FAILED ✓ | SKIPPED ✓ | 2 | 0 | 0 | 0.6 s |
| `failing_test_project` | failure | FAIL / FAIL ✓ | SUCCESS ✓ | FAILED ✓ | 2 | 0 | 0 | 1.4 s |
| `readme_claims_project` | normal | FAIL / FAIL ✓ | SUCCESS ✓ | PASSED ✓ | 3 | 0 | 0 | 1.5 s |
| `bad_bom_arduino_project` | normal | FAIL / FAIL ✓ | SUCCESS ✓ | NO_TESTS ✓ | 4 | 0 | 0 | 52.4 s |
| `undeclared_dependency_project` | failure | FAIL / FAIL ✓ | SUCCESS ✓ | FAILED ✓ | 1 | 0 | 0 | 1.4 s |
| `no_tests_project` | edge | CONDITIONAL_PASS / CONDITIONAL_PASS ✓ | SUCCESS ✓ | NO_TESTS ✓ | 1 | 0 | 0 | 2.0 s |
| `node_project` | normal | PASS / PASS ✓ | SUCCESS ✓ | PASSED ✓ | 0 | 0 | 0 | 1.3 s |
| `arduino_sketch_no_bom` | edge | FAIL / FAIL ✓ | SUCCESS ✓ | NO_TESTS ✓ | 2 | 0 | 0 | 54.6 s |
| `hanging_test_project` | failure | FAIL / FAIL ✓ | SUCCESS ✓ | FAILED ✓ | 1 | 0 | 0 | 422.2 s |
| `non_english_readme_project` | edge | CONDITIONAL_PASS / CONDITIONAL_PASS ✓ | SUCCESS ✓ | PASSED ✓ | 1 | 0 | 0 | 1.3 s |
| `unreadable_bom_project` | failure | CONDITIONAL_PASS / CONDITIONAL_PASS ✓ | SUCCESS ✓ | NO_TESTS ✓ | 1 | 0 | 0 | 49.1 s |
