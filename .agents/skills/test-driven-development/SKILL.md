---
name: test-driven-development
description: Use when changing software behavior, fixing a bug, or adding a feature; define expected behavior in tests before implementing it.
---

# Test-Driven Development

Use a red-green-refactor cycle: make one behavior fail for the intended reason, implement the smallest change that makes it pass, then improve the code while keeping the tests green.

## Workflow

1. **Establish the expected behavior.** In this repository, use the relevant specification as the authority. If the specification has a gap, update it first, then write or update the tests, then implement.
2. **Write a focused test.** Cover one observable behavior or boundary. Prefer real behavior and clear assertions over tests coupled to implementation details.
3. **Run it and confirm red.** Check that it fails because the behavior is missing or wrong. A syntax error, broken fixture, or unrelated failure does not establish red; fix the test setup and rerun.
4. **Implement minimally.** Change only what is needed to satisfy the failing case. Do not add behavior that the specification does not define; mark unmeasured behavior UNVERIFIED as required by the repository rules.
5. **Run the focused test and confirm green.** Then run the relevant broader test set for the change. Report commands and outcomes accurately; do not describe unrun checks as passing.
6. **Refactor with tests green.** Keep each cleanup separate from behavior changes where practical, and rerun the relevant checks after it.

For a bug, first add a regression test that reproduces the reported failure. For a feature, split the work into small behaviors and complete the cycle for each before moving on.

This cycle is for behavior changes. Pure documentation, formatting, and generated-output updates may not have a meaningful executable test; use the repository's applicable review or validation instead. If a meaningful test cannot be run, explain why and leave the result explicitly unverified rather than claiming success.

Follow the repository's existing test commands and verification requirements. Do not weaken, skip, or rewrite an assertion merely to make a test pass. If implementation or tests expose a specification omission, follow the specification-first gap loop in `AGENTS.md`.

## Source

Adapted for this repository from OpenAI's public [test-driven-development skill](https://github.com/openai/plugins/blob/main/plugins/superpowers/skills/test-driven-development/SKILL.md). The repository specification-first gap loop and verification rules take precedence where they add project-specific requirements.
