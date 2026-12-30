# Lakshmi, a voice agent for India Bharat Bank

Lakshmi is an AI assistant that helps people choose a credit card by talking to them. India Bharat Bank is a made-up bank in India, for customers in India, and everything in `data/` is invented too.

This folder is a starter: the documents, the data, a small working voice pipeline and a plan. Your coding agent builds the rest from `docs/PLAN.md`.

## Set up

You need four things on your computer. Check each one in a terminal:

| Tool | Check | If it's missing |
|---|---|---|
| Git | `git --version` | https://git-scm.com/downloads |
| Node 26, or 24.15 or later | `node --version` | https://nodejs.org |
| uv | `uv --version` | https://docs.astral.sh/uv/getting-started/installation |
| VS Code | | https://code.visualstudio.com |

1. In VS Code, choose **File**, **Open Folder** and pick this folder. Trust the authors when it asks, and install the recommended extensions when it offers.
2. Open a terminal and run these one at a time. `git init` comes first, because `npm install` sets up a git hook.

   ```
   git init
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
4. Run `npm run check:keys`. It names any key that's missing, then says whether Claude and LiveKit accept theirs and how quickly Claude answers.
5. Save your starting point: `git add .` and then `git commit -m "Starter"`. The checks run first.

## Talk to her

Run `npm run dev` and open http://localhost:5173. Tick the box, press **Start call** and allow the microphone. Lakshmi greets you, helps you choose a card, and can start an application or book a callback. Use made-up details: this is a demo.

The cards team's pages are at http://localhost:5173/#/desk. They ask for the `DESK_PASSCODE` in your `.env`.

To put her online, follow `docs/DEPLOY.md`.

Everything is also a VS Code task: **Terminal**, **Run Task**.

## Build the rest

Open Claude Code in VS Code with its icon in the sidebar, or run `claude` in the terminal. Add the browser tool once, so it can look at its own work:

```
claude mcp add playwright -- npx -y @playwright/mcp@latest
```

Read `docs/SPEC.md` and `docs/PLAN.md`, and change anything you disagree with. Then ask:

> Please implement Phase 1 of the plan for the pilot.

Review what it did, then ask for the next phase, or for the rest in one go:

> Please implement the plan for the pilot.

## If something goes wrong

- **`npm install` fails at lefthook**: run `git init`, then `npm install` again.
- **PowerShell says running scripts is disabled**: run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
- **Lakshmi never joins the call**: look at the `agent` lines in the terminal. A wrong LiveKit key or a missing `AGENT_API_KEY` is the usual cause, and `npm run check:keys` confirms it.
- **Your change to Lakshmi didn't do anything**: the backend's code and the web app reload by themselves. Lakshmi's code, her instructions in `backend/instructions.md` and the records in `data/` don't. Stop `npm run dev` with Ctrl+C and start it again.
- **Too many calls**: one visitor can make 20 calls an hour, and there can be 30 a day in total. On your own computer every call is yours. Wait, or stop `npm run dev` and delete `backend/india_bharat.db`, which deletes the saved calls too.
- **You can't hear her**: check that the browser tab isn't muted.

The project's structure follows Ed Donner's [UnderCover](https://github.com/ed-donner/undercover).
