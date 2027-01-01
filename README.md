# Lakshmi, a voice agent for India Bharat Bank

Lakshmi is an AI assistant that helps people choose a credit card by talking to them. India Bharat Bank is a fictitious bank in India, for customers in India, and everything in `data/` is invented too.

The pilot is built and online. `docs/ARCHITECTURE.md` shows how it works, with diagrams, the models and every tool. `docs/STATUS.md` says how well it does, and what's still open.

## Where to find things

| If you want to change | Look in |
|---|---|
| What Lakshmi says and how she behaves | `backend/instructions.md` |
| The cards, the FAQ, the approved scripts, the limits and the opening hours | `data/` |
| A rule of the bank, such as who can get a card | `backend/rules/` |
| What a card earns and costs in a year, and the exchange rates | `backend/rules/card_value.py` and `backend/exchange_rates.py` |
| What a call saves, how many calls there can be, how one ends | `backend/calls/` |
| The API's addresses | `backend/routes/` |
| What Lakshmi can do | `agent/tools.py`. What Claude fills in is in `agent/tool_inputs.py`, and what it hears back is in `agent/tool_replies.py` |
| Her voice, her speech recognition and her Claude settings | `agent/voice.py` |
| Silence, lost replies and lost connections on a call | `agent/call.py` |
| How long a call lasts, and what's saved once it's over | `agent/time_limits.py` and `agent/ending.py` |
| What happens when a customer types their details | `web/src/call/DetailsForm.tsx`, `backend/calls/on_screen.py` and `agent/typed_details.py` |
| The caller's page | `web/src/call/` |
| The team's pages | `web/src/desk/` |
| Colors, spacing and print | `web/src/styles/` |
| Whether a figure Lakshmi gave can be explained | `backend/figures/` |
| The test customers and how they're scored | `agent/evaluate/` and `data/evals/` |

**To follow one call through the code:** the page asks `backend/routes/caller.py` for a call. LiveKit sends for Lakshmi, and `agent/main.py` answers. `agent/lakshmi.py` gives Claude her instructions and her tools. Each tool in `agent/tools.py` asks `backend/routes/lakshmi.py`, which checks `backend/rules/` and saves with `backend/calls/`. The page reads the result once a second.

Tests sit next to the code: `backend/tests/`, `agent/tests/`, `*.test.tsx` in `web/src/`, and `e2e/` for whole pages in a real browser.

## Set up

You need four things on your computer. Check each one in a terminal:

| Tool | Check | If it's missing |
|---|---|---|
| Git | `git --version` | https://git-scm.com/downloads |
| Node 26, or 24.15 or later | `node --version` | https://nodejs.org |
| uv | `uv --version` | https://docs.astral.sh/uv/getting-started/installation |
| VS Code | | https://code.visualstudio.com |

1. In VS Code, choose **File**, **Open Folder** and pick this folder. Trust the authors when it asks, and install the recommended extensions when it offers.
2. Open a terminal and run these one at a time. If you downloaded the folder instead of cloning it, run `git init` first, because `npm install` sets up a git hook.

   ```
   uv sync
   npm install
   ```

3. If you don't have a `.env` file yet, make one with `cp .env.example .env`. Then put each key after its `=`:

   - **Claude**: create an API key at https://platform.claude.com and add a little credit.
   - **LiveKit**: create a free project at https://cloud.livekit.io, then copy its URL, API key and secret from the project's settings.
   - **Lakshmi's own key**: run this, and paste the line it prints over the empty `AGENT_API_KEY=` line. The backend gives the bank's records only to someone who has it.

     ```
     uv run python -c "import secrets; print('AGENT_API_KEY=' + secrets.token_hex(32))"
     ```
   - **The team's passcode**: do the same for the empty `DESK_PASSCODE=` line. The cards team types it to see the calls, so share it only with them.

     ```
     uv run python -c "import secrets; print('DESK_PASSCODE=' + secrets.token_hex(10))"
     ```
4. Run `npm run check:keys`. It names any key that's missing, then says whether Claude and LiveKit accept theirs and how quickly Claude answers. If you've added a Deepgram key, the backup for LiveKit's speech, it tries that too.

## Talk to her

Run `npm run dev` and open http://localhost:5173. Tick the box, press **Start call** and allow the microphone. Lakshmi greets you, helps you choose a card, and can start an application or book a callback. Use made-up details: this is a demo.

The cards team's pages are at http://localhost:5173/#/desk. They ask for the `DESK_PASSCODE` in your `.env`.

To put her online, follow `docs/DEPLOY.md`.

Everything is also a VS Code task: **Terminal**, **Run Task**.

## Change something

Open Claude Code in VS Code with its icon in the sidebar, or run `claude` in the terminal. Add the browser tool once, so it can look at its own work:

```
claude mcp add playwright -- npx -y @playwright/mcp@latest
```

Then say what you want in plain words. It reads the documents in `docs/` first, and keeps to `docs/CODE_STANDARDS.md`. Run `npm run check` before you put a change online.

## If something goes wrong

- **`npm install` fails at lefthook**: run `git init`, then `npm install` again.
- **PowerShell says running scripts is disabled**: run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
- **Lakshmi never joins the call**: look at the `agent` lines in the terminal. A wrong LiveKit key or a missing `AGENT_API_KEY` is the usual cause, and `npm run check:keys` confirms it.
- **Your change to Lakshmi didn't do anything**: the backend's code and the web app reload by themselves. Lakshmi's code, her instructions in `backend/instructions.md` and the records in `data/` don't. Stop `npm run dev` with Ctrl+C and start it again.
- **Too many calls**: one visitor can make 20 calls an hour, and there can be 30 a day in total. On your own computer every call is yours. Wait, or stop `npm run dev` and delete `backend/india_bharat.db`, which deletes the saved calls too.
- **You can't hear her**: check that the browser tab isn't muted.

The project's structure follows Ed Donner's [UnderCover](https://github.com/ed-donner/undercover).
