# Status

Phases 1 to 5 of `docs/PLAN.md` are done. Lakshmi knows the bank's cards, recommends one, checks who is likely to get it, reads the key facts, and starts an application or books a callback. The backend enforces the rules on everything she saves.

The caller sees the card, their details and the reference number on the page as the call goes on. The team can open every call with a passcode.

A person has completed two applications and one callback by voice, opened a call on the team's pages, and tried the page with the microphone blocked. Phase 6 is next: scoring her against the test callers.

## What's built

- `backend/`: `POST /api/calls` creates a call and asks Lakshmi to join it, with at most 5 calls at once and 20 an hour for each visitor. `docs/PLAN.md` lists every operation.
  - `records.py` loads the bank's records from `data/` when the backend starts, and stops it if one is badly formed.
  - `rules.py` says which cards a customer is likely to get and why not the others, whether a callback can be at a given time, and hides private numbers in text. Every age, income, day and hour comes from `data/`.
  - `GET /api/knowledge` gives Lakshmi her instructions, the cards, the FAQ, the objections, the settings and the scripts. It needs `AGENT_API_KEY`.
  - `calls.py` is what a call can save: turns, the card on screen, eligibility checks, key facts read, one application and one callback, which can be changed on the same call. Both are saved with the customer's own words of consent, once Lakshmi has read their details back. It refuses whatever breaks a rule, and says why in words Lakshmi can say.
  - `desk.py` lets the team read the calls and her instructions, with `DESK_PASSCODE`.
  - The details Lakshmi has taken down are on the caller's page before anything is saved. The backend keeps them in memory only, and drops them when the call ends.
  - `database.py` holds it all in `backend/india_bharat.db`, which git ignores.
- `agent/`: Lakshmi, on Claude Haiku 5.5, with an Indian English voice and speech recognition set to Indian English.
  - `main.py` answers a call, speaks the approved opening and keeps what was said out of LiveKit's log lines.
  - `prompt.py` puts together what she knows: her instructions in `backend/instructions.md`, the bank's records and the time in India.
  - `tools.py` has the seven things she can do. When the backend refuses one, she gets the reason and tells the customer.
  - `call.py` looks after the call. It saves each turn with its reply time, handles silence, warns at 7 minutes and ends at 8, always records an outcome, apologizes when a reply from Claude is lost, and apologizes and ends the call if the backend stops answering.
  - `speech.py` spells out mobiles, emails and reference numbers for the voice.
  - `check.py` checks your keys and times Claude.
- `web/`: the pages. The demo notice from rule 14 of `docs/SPEC.md` stays at the top of every one. Every fee and rate comes from the backend.
  - The caller's page starts a call, shows whether Lakshmi is listening, thinking or speaking, and what you both say. The card, your details and the reference number appear beside it, or below it on a phone. After an application it shows a Key Fact Statement that prints on one A4 page.
  - The team's pages are at `#/desk`: the list of calls, each call in full, and Lakshmi's instructions to read. The passcode is kept only while the page is open.
- `e2e/`: tests of every page in a real browser, playing Lakshmi's part through the API with made-up keys. They save screenshots in `e2e/screenshots/`, which git ignores.
- `data/`: all the bank's records and the test callers, for a bank in India: rupees, India time, and the Reserve Bank of India's card rules as listed in `docs/SPEC.md`. The tests check that they agree with each other.

## How to run it

- `npm run check:keys` names any key missing from `.env`, checks the Claude and LiveKit ones, and times Haiku 5.5
- `npm run dev` starts the backend on port 8000, Lakshmi, and the web app on http://localhost:5173. The team's pages are at http://localhost:5173/#/desk
- `uv run -m agent console --text` lets you type to Lakshmi in the terminal, with no microphone. The backend has to be running, so start `npm run dev` first
- `npm run check` runs every check

## How quickly Lakshmi replies

**Now that she knows everything, on a poor connection:** two live calls on December 29, 2026, with 30 replies.

| | Wait for Lakshmi |
|---|---|
| Median | 2.77 s |
| Slowest | 40.05 s |
| Fastest | 1.48 s |

Two more calls on December 30, for Phase 5, had 39 replies with a median of 2.67 seconds and a slowest of 14.76. The connection to Claude dropped during them too.

That misses the spec's two seconds. In the first two calls the laptop's connection failed 41 of 276 checks, and the log shows her retrying Claude before every wait of more than ten seconds. The quick replies took 1.5 to 2 seconds, so the connection is the likely cause of the rest, but that isn't proven. Phase 7 measures it again from LiveKit Cloud.

**In Phase 1, before she knew the cards:** one live call on December 29, 2026, after the bank moved to India, with Haiku 5.5, Anjali's voice and speech recognition set to Indian English. Everything ran on a laptop with `npm run dev`. The laptop's clock wasn't on India time and LiveKit connected it through a region outside India, so a caller in India may get different times. The wait is from the caller's last word to Lakshmi's first. She answered ten questions, and eight of the waits were logged:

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
- **The limit of 20 calls an hour covers you too.** On your own computer every call comes from one address. The README says how to start again.
- **People who share an internet address share the 20 calls an hour.** That includes offices, and many people on Indian mobile networks.
- **Welcome offers aren't on the page.** The records word them for the voice, as in "2 lakh miles", and the page would need them as figures. Lakshmi still says them.
- **The page has been checked in Chromium only.** Nobody has tried it in Safari or Firefox, on a real phone, or with a real screen reader.
- **Three sentences she says need Compliance's approval.** `still_there` and `reply_lost` are new in `data/scripts.json`, and the apology for when the backend is down is in `agent/call.py`. The other scripts were approved already.
- **She can still be quiet for 6 to 11 seconds when the connection to Claude drops.** That's how long it took in two voice calls with a pretend Claude that stalled: 6 in the middle of a reply, 11 when nothing arrived. Then she apologizes and asks the customer to say it again.
- **She may offer a callback further ahead than the bank allows.** FAQ-014 offers one to someone who needs more time in their job, and she sometimes says it could be "for after your third month". Her instructions tell her not to, and the backend refuses anything past 14 days.
- **Names and emails are easy to mishear.** The speech service writes "Iyer" as "Ayer" or "a year". Lakshmi now asks the customer to spell their email, and shows it on the page before anything is saved. A customer can't type a correction, so on a poor connection it can use up a lot of the call.
- **A call that runs out of time saves nothing if the customer hasn't said yes yet.** That happened on a test call on December 30, 2026: three dropped connections and a misheard email used up the 8 minutes. The page says that nothing was applied for, but the approved goodbye doesn't.
- **How she words things varies from call to call.** The rules hold every time because the backend enforces them, but the rest is up to Claude. In typed trials she sometimes asked two questions at once. Phase 6 measures this over many calls.
- **Whether the words mean yes is Lakshmi's judgment.** The backend refuses unless the customer really said the words she gives as their consent, but can't tell what they meant. Phase 6 checks that against transcripts.
- **Some split private numbers can still be saved.** A number split across turns is hidden, unless a word comes before the rest of it, as in "and 0123". If Lakshmi speaks in between, it's hidden only when it's read in groups of four. A part of exactly ten digits that starts with 6 to 9 is kept, because it looks like a mobile.
- **Bank holidays aren't in the records.** The callback rule refuses weekends, but would accept Republic Day, for example.
- **A password with letters in it isn't hidden.** The masking hides digits after "password", as the plan says, but can't tell which words are a password. It also can't hide numbers written as words.
- **The held-out callers were moved to India by a script.** It checked the incomes, the likely cards, the times and the old figures, but nobody has read the wording.
- **Many replies are too slow on this laptop.** See the times above. Phase 7 times her again, when she runs on LiveKit Cloud and no longer reaches Claude through a laptop's connection.
- **Lakshmi doesn't reload when her code changes.** LiveKit moved that to its own command line tool, `lk agent dev`. Restart `npm run dev` after changing `agent/`, `backend/instructions.md` or `data/`.
- **Claude's thinking is left out after a tool call, and only Haiku 5.5 is known to accept that.** Anthropic's guides say to send it back unchanged, and LiveKit's plugin drops it. `npm run check:keys` shows Haiku's tool calls work anyway. Nothing we run tests Opus 5.6, so check it if we switch.
