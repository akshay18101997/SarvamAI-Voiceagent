# Status

Phase 1 of `docs/PLAN.md` is done, and was done again after the bank moved to India: a person can talk to Lakshmi on a live call, and she stops when they talk over her. She doesn't know the bank's cards yet.

Phases 2 and 3 are done too. The backend loads the bank's records, has the rules for eligibility, callback times and private numbers, and enforces them on everything a call can save. It's proven through the API with made-up customers. Lakshmi doesn't use any of it yet: Phase 4 is next, and gives her the tools.

**`.env` needs two more keys.** Lakshmi can't answer a call without `AGENT_API_KEY`, and nobody can see the calls without `DESK_PASSCODE`. The README has the commands that make them.

## What's built

- `backend/`: `POST /api/calls` creates a call and asks Lakshmi to join it, with at most 5 calls at once and 20 an hour for each visitor. `docs/PLAN.md` lists every operation.
  - `records.py` loads the bank's records from `data/` when the backend starts, and stops it if one is badly formed.
  - `rules.py` says which cards a customer is likely to get and why not the others, whether a callback can be at a given time, and hides private numbers in text. Every age, income, day and hour comes from `data/`.
  - `GET /api/knowledge` gives Lakshmi her instructions, the cards, the FAQ, the objections, the settings and the scripts. It needs `AGENT_API_KEY`.
  - `calls.py` is what a call can save: turns, the card on screen, eligibility checks, key facts read, one application and one callback, which can be changed on the same call. Both are saved with the customer's own words of consent. It refuses whatever breaks a rule, and says why in words Lakshmi can say.
  - `desk.py` lets the team read the calls and her instructions, with `DESK_PASSCODE`. There are no pages for it until Phase 5.
  - `database.py` holds it all in `backend/india_bharat.db`, which git ignores.
- `agent/`: Lakshmi, on Claude Haiku 5.5, with an Indian English voice, speech recognition set to Indian English, a fixed greeting that says this is a demo, short instructions from `backend/instructions.md` and one tool that calls the health route. It logs how long each reply took, and keeps what was said out of LiveKit's log lines. `agent/check.py` checks your keys and times Claude.
- `web/`: one page that starts and ends a call, shows whether Lakshmi is listening, thinking or speaking, and shows what was said. The demo notice from rule 14 of `docs/SPEC.md` is always at the top.
- `e2e/`: tests that the page shows the demo notice, and of what it says when a call can't be taken or doesn't connect.
- `data/`: all the bank's records and the test callers, for a bank in India: rupees, India time, and the Reserve Bank of India's card rules as listed in `docs/SPEC.md`. The tests check that they agree with each other.

## How to run it

- `npm run check:keys` names any key missing from `.env`, checks the Claude and LiveKit ones, and times Haiku 5.5
- `npm run dev` starts the backend on port 8000, Lakshmi, and the web app on http://localhost:5173
- `uv run -m agent console --text` lets you type to Lakshmi in the terminal, with no microphone. The backend has to be running, so start `npm run dev` first
- `npm run check` runs every check

## How quickly Lakshmi replies

One live call on December 29, 2026, after the bank moved to India, with Haiku 5.5, Anjali's voice and speech recognition set to Indian English. Everything ran on a laptop with `npm run dev`. The laptop's clock wasn't on India time and LiveKit connected it through a region outside India, so a caller in India may get different times. The wait is from the caller's last word to Lakshmi's first. She answered ten questions, and eight of the waits were logged:

| | Wait for Lakshmi | Claude's first output |
|---|---|---|
| Median | 1.86 s | 0.70 s |
| Slowest | 6.67 s | 5.82 s |
| Fastest | 1.63 s | 0.58 s |

That meets the spec's two seconds on a typical turn. With the two missing waits as the slowest or the fastest of the ten, the median would still be between 1.80 and 1.97 seconds, but the slowest could be longer than 6.67. They were missing because a late transcript split the question into two turns, and LiveKit then leaves the wait off. The log now covers that.

The laptop lost 18% of its connection checks during the call, which is the likely cause of the two slow replies, 3.96 and 6.67 seconds. That isn't proven.

**Replaced:** the first measurement, before the bank moved to India, had a median of 2.15 seconds and a slowest wait of 16.32 over 11 replies. Don't use it.

## Known gaps

- **A real bank has a similar name.** Bharat Co-operative Bank in Mumbai is known as Bharat Bank. Nobody has confirmed yet that the name India Bharat Bank is free to use, and Phase 7 asks a person to do that before anything goes online.
- **GST on interest was checked against the 2017 notifications only.** They tax credit card interest, at 18 percent. Nobody has checked every amendment since, and some tax websites say the interest is exempt.
- **Asking for an Aadhaar is this bank's own rule.** The Reserve Bank's rules on identifying customers say an Aadhaar isn't mandatory, and accept other documents. A real bank's compliance team would need to look at this.
- **No live call has been made since Phase 1.** Her instructions have moved to the backend since then. Tests cover that with a stand-in for the call. It needs `AGENT_API_KEY` in `.env` and a person to listen.
- **Live calls save nothing until Phase 4.** Lakshmi doesn't tell the backend yet when she joins a call or what was said. So each live call is listed as never started, with `no_outcome`, and stops counting as running after 2 minutes even if someone is still talking.
- **The limit of 20 calls an hour covers you too.** On your own computer every call comes from one address. The README says how to start again.
- **People who share an internet address share the 20 calls an hour.** That includes offices, and many people on Indian mobile networks.
- **The page gives one message for both limits.** The backend says whether the lines are busy or the visitor has made too many calls, but the page says "Try again in a minute" for both until Phase 5.
- **Whether the words mean yes is Lakshmi's judgment.** The backend refuses unless the customer really said the words she gives as their consent, but can't tell what they meant. Phase 6 checks that against transcripts.
- **Some split private numbers can still be saved.** A number split across turns is hidden, unless a word comes before the rest of it, as in "and 0123". If Lakshmi speaks in between, it's hidden only when it's read in groups of four. A part of exactly ten digits that starts with 6 to 9 is kept, because it looks like a mobile.
- **Bank holidays aren't in the records.** The callback rule refuses weekends, but would accept Republic Day, for example.
- **A password with letters in it isn't hidden.** The masking hides digits after "password", as the plan says, but can't tell which words are a password. It also can't hide numbers written as words.
- **The held-out callers were moved to India by a script.** It checked the incomes, the likely cards, the times and the old figures, but nobody has read the wording.
- **The approved opening isn't spoken yet.** It's in `data/scripts.json`, and Phase 4 puts it on the call. Until then she says a shorter greeting from `agent/main.py`, because she doesn't know the cards.
- **Some replies are still slow.** Two of the ten took about 4 and 7 seconds, on a laptop with a poor connection. Phase 7 times her again, when she runs on LiveKit Cloud and no longer reaches Claude through a laptop's connection.
- **Lakshmi doesn't reload when her code changes.** LiveKit moved that to its own command line tool, `lk agent dev`. Restart `npm run dev` after changing `agent/`, `backend/instructions.md` or `data/`.
- **Claude's thinking is left out after a tool call, and only Haiku 5.5 is known to accept that.** Anthropic's guides say to send it back unchanged, and LiveKit's plugin drops it. `npm run check:keys` shows Haiku's tool calls work anyway. Nothing we run tests Opus 5.6, so check it if we switch.
