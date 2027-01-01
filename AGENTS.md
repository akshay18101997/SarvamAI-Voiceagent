# India Bharat Bank voice agent

## What this is

India Bharat Bank is a fictional bank in India, for customers in India. This project builds Lakshmi, a voice agent that helps people choose one of its five credit cards. Anyone can open the web app, press a button and talk to her. She recommends a card, explains it, handles objections, answers questions from an FAQ, and starts an application or books a callback.

You're working with the person who owns the project. They direct the work and review it. You plan, build and check it as `docs/PROCESS.md` describes. They may be on Windows, where the terminal in VS Code is PowerShell, or on a Mac. Give commands that work on their system, and explain things in plain English when they ask.

## Start here

IMPORTANT: before you plan, build or change anything, or answer questions about the project, read each of these files in full:

1. `docs/SPEC.md`: what the business needs
2. `docs/ARCHITECTURE.md`: how it fits together, which model does what, and every tool and operation
3. `docs/TECH_STACK.md`: the tech choices, what each costs and what Claude Opus 5.6 needs from our code
4. `docs/CODE_STANDARDS.md`: how to write the code
5. `docs/PROCESS.md`: how to plan, build and check the work
6. `docs/BRAND.md`: how it looks, and how Lakshmi sounds
7. `docs/STATUS.md`: what's running, how to run it, how well it works and the known gaps
8. `docs/PLAN.md`: what was built in each of the twenty-one phases, and why

Treat the documents in `docs/` as the customer's requirements. Build only what they ask for.

## Folders

- `docs/`: the documents above
- `data/`: the bank's records, the FAQ and the test callers, described in `data/README.md`
- `backend/`: the API, the rules and the database
- `agent/`: Lakshmi, and the test customers in `agent/evaluate/`
- `web/`: the caller's page and the team's pages
- `e2e/`: end-to-end tests
- `render.yaml` and `Dockerfile`: how Render and LiveKit Cloud build it, as `docs/DEPLOY.md` describes
- `.vscode/`: the tasks, debug settings and extensions for VS Code

## Easy to get wrong

- LiveKit changes quickly. Look things up with the `livekit-docs` MCP server before you use them, not from memory.
- Claude Opus 5.6 rejects requests that older models accept. The list is in `docs/TECH_STACK.md`, and `agent/tests/test_prompt.py` checks it.
- The rules belong in the backend, in `backend/rules/`. Lakshmi's instructions make her polite; the backend makes her safe.
- Money is in rupees, in lakh and crore, and every time is `Asia/Kolkata`. The Reserve Bank of India's rules we follow are in `docs/SPEC.md`.
- `data/evals/held_out.json` stays closed until you're asked to score it.
- `.env` holds real keys. Never print it, read it or commit it. To see whether the keys work, run `npm run check:keys`.
