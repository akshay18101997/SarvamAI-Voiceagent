# Status

A starter with the voice pipeline wired up and every check in place. Noor can say hello and hold a conversation, but she doesn't know the bank's cards yet. The plan in `docs/PLAN.md` builds the rest.

## What's built

- `backend/`: `GET /api/health`, and `POST /api/calls`, which creates a call and asks Noor to join it. There are no limits on it yet, so don't put it online before Phase 3.
- `agent/`: Noor, on Claude Haiku 5.5, with a fixed greeting, short instructions and one tool that calls the health route. `agent/check.py` checks your keys and times Claude.
- `web/`: one page that starts and ends a call, shows whether Noor is listening, thinking or speaking, and shows what was said.
- `e2e/`: tests of what the page says when a call can't be taken or doesn't connect.
- `data/`: all the bank's records and the test callers. Nothing reads them yet, apart from the tests that check they agree with each other.

## How to run it

- `npm run check:keys` checks the keys in `.env` and times Haiku 5.5
- `npm run dev` starts the backend on port 8000, Noor, and the web app on http://localhost:5173
- `uv run -m agent console --text` lets you type to Noor in the terminal, with no microphone
- `npm run check` runs every check

## Known gaps

- **Nobody has spoken to Noor yet.** The starter was built and tested without real keys, using a scripted stand-in for Claude. The checks pass, but the first live call is still to come. That's Phase 1.
- **Noor doesn't reload when her code changes.** LiveKit moved that to its own command line tool, `lk agent dev`. Restart `npm run dev` after changing `agent/`.
- **One question about Claude's thinking is open.** Anthropic's guides say to send it back unchanged after a tool call, and don't say what happens if it's left out altogether. LiveKit's plugin leaves it out. `npm run check:keys` answers this for Haiku 5.5 in one line: "tool calls work" or the error. Nothing we run tests Opus 5.6, so ask again if we switch to it.
