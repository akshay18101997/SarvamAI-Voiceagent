# Status

Phase 1 of `docs/PLAN.md` is being done again, because the bank moved to India: a person can talk to Lakshmi on a live call, and she stops when they talk over her. She doesn't know the bank's cards yet.

## What's built

- `backend/`: `GET /api/health`, and `POST /api/calls`, which creates a call and asks Lakshmi to join it. There are no limits on it yet, so don't put it online before Phase 3.
- `agent/`: Lakshmi, on Claude Haiku 5.5, with an Indian English voice, a fixed greeting that says this is a demo, short instructions and one tool that calls the health route. It logs how long each reply took, and keeps what was said out of LiveKit's log lines. `agent/check.py` checks your keys and times Claude.
- `web/`: one page that starts and ends a call, shows whether Lakshmi is listening, thinking or speaking, and shows what was said. The demo notice from rule 14 of `docs/SPEC.md` is always at the top.
- `e2e/`: tests that the page shows the demo notice, and of what it says when a call can't be taken or doesn't connect.
- `data/`: all the bank's records and the test callers, for a bank in India: rupees, India time, and the Reserve Bank of India's card rules as listed in `docs/SPEC.md`. Nothing reads them yet, apart from the tests that check they agree with each other.

## How to run it

- `npm run check:keys` checks the keys in `.env` and times Haiku 5.5
- `npm run dev` starts the backend on port 8000, Lakshmi, and the web app on http://localhost:5173
- `uv run -m agent console --text` lets you type to Lakshmi in the terminal, with no microphone
- `npm run check` runs every check

## How quickly Lakshmi replies

**Replaced.** These times are from before the bank moved to India, and Phase 1 is measuring them again.

One live call on December 29, 2026, with Haiku 5.5, from a laptop running everything with `npm run dev`. The wait is from the caller's last word to Lakshmi's first, over 11 replies. She had her earlier voice, Olivia, on that call:

| | Wait for Lakshmi | Claude's first output |
|---|---|---|
| Median | 2.15 s | 0.78 s |
| Slowest | 16.32 s | 11.71 s |
| Fastest | 1.50 s | 0.55 s |

The spec asks for two seconds on a typical turn, so this just misses it. In the slowest reply, a request to Claude stalled for 10 seconds and was sent again. Minutes after the call, the laptop was losing 8% of its internet traffic, which is the likely cause of the slow replies, but that isn't proven.

## Known gaps

- **A real bank has a similar name.** Bharat Co-operative Bank in Mumbai is known as Bharat Bank. Nobody has confirmed yet that the name India Bharat Bank is free to use, and Phase 7 asks a person to do that before anything goes online.
- **GST on interest was checked against the 2017 notifications only.** They tax credit card interest, at 18 percent. Nobody has checked every amendment since, and some tax websites say the interest is exempt.
- **Asking for an Aadhaar is this bank's own rule.** The Reserve Bank's rules on identifying customers say an Aadhaar isn't mandatory, and accept other documents. A real bank's compliance team would need to look at this.
- **The held-out callers were moved to India by a script.** It checked the incomes, the likely cards, the times and the old figures, but nobody has read the wording.
- **The approved opening isn't spoken yet.** It's in `data/scripts.json`, and Phase 4 puts it on the call. Until then she says a shorter greeting from `agent/main.py`, because she doesn't know the cards.
- **Lakshmi's typical reply is slightly over two seconds.** The owner accepted this for now. Phase 7 times it again, when Lakshmi runs on LiveKit Cloud and no longer reaches Claude through a laptop's connection.
- **Lakshmi doesn't reload when her code changes.** LiveKit moved that to its own command line tool, `lk agent dev`. Restart `npm run dev` after changing `agent/`.
- **Claude's thinking is left out after a tool call, and only Haiku 5.5 is known to accept that.** Anthropic's guides say to send it back unchanged, and LiveKit's plugin drops it. `npm run check:keys` shows Haiku's tool calls work anyway. Nothing we run tests Opus 5.6, so check it if we switch.
