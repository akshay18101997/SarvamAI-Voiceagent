# Process

`uv sync` and `npm install` at the repo root install everything, including a git pre-commit hook. `npm run dev` starts the backend, Lakshmi and the web app.

`npm run check` runs every check:

- Python: ruff (lint and format), pyright, and pytest with 80% coverage
- TypeScript: ESLint, Prettier, tsc, and vitest with 80% coverage
- Playwright end-to-end tests

The pre-commit hook runs the format, lint, type and unit test checks on every commit.

## Planning

`docs/PLAN.md` has the plan for the pilot and for versions 1.1 to 1.3, which are all built. When asked to plan something new, write it to `docs/PLAN_<NAME>.md` and write no code.

- Split the work into phases, usually 5 to 7, each building on the last.
- Give each phase detailed success criteria that you can verify yourself: tests that pass, commands and their output, API calls and their responses, and pages you check in the browser with the Playwright MCP server. Write each one as a checkbox.
- Mark the criteria that need a person, such as speaking to Lakshmi or creating an account, with **(person)**.
- Then stop and wait until you are asked to implement the plan.

## Implementing

When asked to implement the plan, as in "Please implement the plan for the pilot", build every phase in order. For each phase:

1. Build it, with tests.
2. Check every success criterion and fix whatever fails.
3. Tick off its criteria in `docs/PLAN.md` and update `docs/STATUS.md`.
4. Commit. The pre-commit hook runs the checks; if it fails, fix the problem and commit again.

Don't stop between phases, except at a criterion marked **(person)**. There, say what you need, in one short list. If the rest of the plan doesn't depend on it, carry on and leave the box empty.

When the last phase is done, run `npm run check` and report the results.

## Rules

- Add tests with each change. Tests never call a model or a speech service. Use the scripted Claude in `agent/tests/stub_claude.py`.
- LiveKit changes quickly, and what you remember may be out of date. Before you use a part of LiveKit for the first time, look it up with the `livekit-docs` MCP server or read the installed package.
- Outside a plan, commit each change once you have checked it.
- Run `npm run check` before you hand work over.
- Never use `git commit --no-verify`.
- Never lower a threshold, turn off a rule or exclude a file to get a green run. If a rule looks wrong, stop and ask.
- Keep `docs/STATUS.md` and `docs/ARCHITECTURE.md` up to date.
- Never push, and never deploy or spend money on a service, unless you're asked to.
- Don't open `data/evals/held_out.json` unless you're asked to score it. Never write Lakshmi's instructions from anything in `data/evals/` or `data/security/`.
- Everything must work on Windows: write `package.json` scripts as `uv run` commands or `.mjs` files.
- Say plainly what you couldn't check. A call nobody has listened to hasn't been tested.
