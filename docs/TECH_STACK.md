# Tech stack

- `backend/`: FastAPI and SQLite. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. It holds the bank's records, creates calls, enforces the rules and serves the web app in production.
- `agent/`: Lakshmi, built on LiveKit Agents. She reaches the bank's records and saves details only through the backend's API.
- `web/`: React, Vite and TypeScript, with LiveKit's React components for the call.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. Lakshmi never sees `data/evals/` or `data/security/`.

Python 3.13 with uv, all in the root `pyproject.toml`. It includes `tzdata`, because Windows has no list of time zones for Python to use. Node 26. Keys are in `.env`. `.env.example` lists them, and the README says where to get each one.

## How a call works

```
Caller's browser  <-- audio -->  LiveKit Cloud  <-- audio -->  Lakshmi (agent/)
       |                                                        |-- speech to text  (LiveKit Inference)
       |                                                        |-- the reply       (Claude, Anthropic API)
       |                                                        |-- text to speech  (LiveKit Inference)
       +---- start a call, show the card ---->  backend/  <-----+  records, rules, saved details
```

`docs/ARCHITECTURE.md` has the whole picture, step by step.

| Part | Choice | Setting |
|---|---|---|
| Call audio, turn taking and interruptions | LiveKit Agents, open source (Apache 2.0) | `livekit-agents~=1.9.7` |
| Speech to text | AssemblyAI, through LiveKit Inference | `assemblyai/assemblyai-stt-3-7-realtime-agent`, set to Indian English (`en-IN`) |
| The brain | Claude Haiku 5.5, low effort | `claude-haiku-5-5`, or the model in `CLAUDE_MODEL` |
| Text to speech | Inworld's Anjali voice, through LiveKit Inference | `inworld/inworld-tts-2`, at 1.1 times normal speed |
| Backup for both speech services | Deepgram, straight from its servers in India | `nova-3` for hearing, set to `en-IN`, and `flux-meena-en` for the voice. Only with `DEEPGRAM_API_KEY` |
| Test callers | Claude Haiku 5.5 plays the caller | `claude-haiku-5-5` |
| Judging the test calls | The script checks the facts, and a separate helper reads the transcripts in Claude Code | no API calls |

If Inworld fails, LiveKit switches to another company's voice on its own, first Cartesia and then Deepgram, and Lakshmi sounds different until the call reconnects. We've never seen it happen.

**When LiveKit refuses altogether, Deepgram takes over.** That's what happens when LiveKit's free speech credit runs out, because it covers every company LiveKit offers. `agent/backup.py` asks LiveKit first on every call, and moves to Deepgram the moment it refuses. A call that has switched keeps Deepgram's voice to the end, and she goes back to LiveKit on the next call once there's credit. Hearing and voice switch separately. Without a Deepgram key, nothing changes and the call ends.

Two accounts cover everything: Anthropic for Claude, and LiveKit Cloud for the call and both speech services. Deepgram is a third, for the backup only.

**Exchange rates come from [Frankfurter](https://frankfurter.dev).** It's free, needs no account or key, and has no daily or monthly cap. `backend/exchange_rates.py` asks for every rate to the rupee when the backend starts and once an hour, so no call waits for it. If that fails, it tries again a minute later. The request says nothing about a caller. If it fails, the rates from before stay, and if there are none, Lakshmi asks for the amount in rupees. It promises no uptime. The rates are averages of what central banks publish, not what a card network would charge.

## Claude in a voice call

Claude reads and writes text. It doesn't take in or produce audio, so speech services sit on either side of it.

**Haiku 5.5 is the default, to keep the cost down.** Anything that calls the Claude API uses it and no other model. It's also the quickest: Anthropic rates its speed "Fastest" and Opus 5.6's "Moderate", and in a voice call a slow reply feels like a dropped line. What we may give up is judgment, such as noticing that someone who wants miles carries a balance. Phase 6 scores whether Haiku is good enough. One line in `.env` switches:

```
CLAUDE_MODEL=claude-opus-5-6
```

What Opus 5.6 needs from our code, in case we switch. The first five return an error if we get them wrong:

1. **No sampling settings.** Leave out `temperature`, `top_p` and `top_k`.
2. **Thinking can't be turned off.** Leave out `thinking`, and use effort `low` to keep it short.
3. **No forced tool calls.** `tool_choice` can only be `auto` or `none`. Say in the instructions when to use a tool.
4. **The last message must come from the caller's side.** LiveKit's plugin works around this for older models only. Speaking fixed text from inside a tool breaks the rule unless it uses `add_to_chat_ctx=False` (design decision 6 in `docs/PLAN.md`).
5. **30-day data retention**, unless Anthropic has made your organization exempt.
6. **Thinking counts toward `max_tokens`.** We allow 2,048, so a short reply isn't cut off.
7. **Prompt caching.** `caching="ephemeral"` keeps the bank's records cached between turns, which cuts their cost by 95% from the second turn.
8. **A list of choices in a tool can't also be null**, unless the choices are a type of their own. Claude refuses the whole request, so every reply fails. That's why `Employment` in `agent/tool_inputs.py` is a class.

**One connection to Claude lasts the whole call.** LiveKit starts a reply as soon as it thinks the customer has finished, and drops it if they go on. Over HTTP/1.1 that closes the connection, and the real reply waits for a new one. So `agent/voice.py` uses HTTP/2, which needs the small `h2` package that `httpx2[http2]` brings in. It also gives up on a new connection after 1 second, not 5, and tries 3 more times. HTTP/2's debug log shows every header, including the Claude key, so `agent/logs.py` turns it off.

Haiku 5.5 refuses 1, 4 and 8 too, and 6 also applies to it. Caching works the same way and cuts the cost by 90%.

`agent/tests/test_prompt.py` checks 1 to 4 and 8 on the exact request we send, for both models.

## What it costs

| | Opus 5.6 | Haiku 5.5 |
|---|---|---|
| Input, per million tokens | $4.00 | $0.10 |
| Cached input | $0.20 | $0.01 |
| Output | $20.00 | $0.50 |
| Claude's part of a call that ends in an application | about $0.22, our estimate | $0.0076, measured |
| Claude's part of a shorter call | about $0.07, our estimate | $0.0025, measured |

The measured figures are medians from the 20 test callers in round 3 of Phase 6, on December 30, 2026: 5 calls that ended in an application, and 15 that didn't. They're Lakshmi's part only, in typed calls. An application used about 444,000 cached tokens and 2,500 of output. The Opus figures are the same tokens at its prices. It would use a different number of tokens, so expect them to be off.

LiveKit Cloud's free plan includes, each month:

- 1,000 minutes of agent time, 5 calls at once and one deployed agent, which is all we need
- **$2.50 of speech to text and text to speech, which LiveKit puts at about 50 minutes.** That's roughly ten five-minute calls, and it's the limit you'll meet first. It's a hard cap: once it's used up, calls fail until the first of the next month, unless Deepgram is set up. December 2026's was used up by the 30th. Scoring her with `agent.evaluate` uses none of it. The next plan is $50 a month.

## Hosting

- **Lakshmi** runs on LiveKit Cloud, deployed with `lk agent create`.
- **The backend and the web app** run together as one web service on Render.

`docs/DEPLOY.md` has the steps, the settings and what each plan costs.

A free Render service sleeps after 15 minutes without a visitor and takes about a minute to wake. It also loses its disk when it restarts, and the saved calls with it. LiveKit's free plan doesn't keep Lakshmi awake either, so the first call after a quiet spell can take longer to connect. That's fine for trying things out. Use paid plans while other people are testing it.

## Sources

Checked on December 29, 2026. Prices, limits and model names change, so check again before you rely on one.

- Claude models and prices: https://platform.claude.com/docs/en/models/overview and https://platform.claude.com/docs/en/about-claude/pricing
- What Opus 5.6 accepts: https://platform.claude.com/docs/en/models/opus-5-6/migration-guide
- What Haiku 5.5 accepts: https://platform.claude.com/docs/en/models/haiku-5-5/overview and https://platform.claude.com/docs/en/build-with-claude/thinking/reference/configuration
- Effort levels: https://platform.claude.com/docs/en/build-with-claude/effort
- Claude in LiveKit: https://docs.livekit.io/agents/models/llm/anthropic/
- LiveKit's speech models and voices: https://docs.livekit.io/agents/models/inference/ and https://docs.livekit.io/agents/models/tts/
- Lakshmi's voice: https://inworld.ai/voices/anjali
- LiveKit's plans: https://livekit.com/pricing
- Switching to another speech service: https://docs.livekit.io/agents/logic/fallback-strategies/
- Deepgram's prices, voices and servers in India: https://deepgram.com/pricing, https://developers.deepgram.com/docs/flux-tts/voices and https://developers.deepgram.com/reference/regional-endpoints
- Exchange rates, their limits and where they come from: https://frankfurter.dev/docs/
- Render's free services: https://render.com/docs/free
- Reserve Bank of India's directions on credit cards, updated October 1, 2026, which the callback hours, the key facts and the consent questions follow: https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=13155
- Reserve Bank of India's rules on identifying customers, which say an Aadhaar isn't mandatory. Asking for one is this bank's own choice: https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=13141
- GST on credit card interest: item 27 of https://cbic-gst.gov.in/hindi/pdf/central-tax-rate/Notification12-CGST.pdf leaves it out of the exemption for interest
- GST at 9 percent central plus 9 percent state: item 15 of https://cbic-gst.gov.in/hindi/pdf/central-tax-rate/Notification11-CGST.pdf

The project's structure follows Ed Donner's UnderCover: https://github.com/ed-donner/undercover
