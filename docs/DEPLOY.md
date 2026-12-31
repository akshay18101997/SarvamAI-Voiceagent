# Put it online

The backend and the web app run together as one service on Render. Lakshmi runs on LiveKit Cloud. The two talk over the internet, with a key only they know.

A person does every step here. Nothing goes online by itself: a push to GitHub doesn't start a deploy.

| Part | Where it runs | Region | Settings file |
|---|---|---|---|
| Backend and web app | Render, service `SarvamAI-voiceagent` | Singapore. Render has none in India | `render.yaml` |
| Lakshmi | LiveKit Cloud, agent `lakshmi-online` | `ap-south`, which is Mumbai | `Dockerfile`, `.dockerignore`, `livekit.toml` |

Neither region can be changed later. You would have to create the service or the agent again.

## Every setting

| Setting | Value | Render | LiveKit | Secret |
|---|---|---|---|---|
| `LIVEKIT_URL` | From the LiveKit project's settings | You paste it | Added for you | No |
| `LIVEKIT_API_KEY` | From the LiveKit project's settings | You paste it | Added for you | Yes |
| `LIVEKIT_API_SECRET` | From the LiveKit project's settings | You paste it | Added for you | Yes |
| `AGENT_API_KEY` | A new one, not the one in `.env` | You paste it | In `.env.online` | Yes |
| `DESK_PASSCODE` | A new one, not the one in `.env` | You paste it | Never | Yes |
| `ANTHROPIC_API_KEY` | From the Claude Console, best as a new key | Never | In `.env.online` | Yes |
| `DEEPGRAM_API_KEY` | From the Deepgram console. Leave it out and there's no backup for LiveKit's speech | Never | In `.env.online` | Yes |
| `BACKEND_URL` | The public address, such as `https://sarvamai-voiceagent.onrender.com` | Not needed | In `.env.online` | No |
| `LAKSHMI_NAME` | `lakshmi-online`, the same in both | In `render.yaml` | In the `Dockerfile` | No |
| `VISITOR_HEADER` | `CF-Connecting-IP` | In `render.yaml` | Not needed | No |
| `CALLS` | Leave it out. `off` stops new calls | You add it when you need it | Not needed | No |

The limits are in `data/company.json`, under `calls`: 30 calls a day in total (`max_per_day`), 20 an hour for each visitor, 5 at once, 8 minutes each, and 7 days before a call is deleted (`keep_days`). Changing one needs a commit and a deploy of the backend.

**Keys:** never put one in a file that git keeps, in a chat or in a screenshot. `.env.online` is on git's ignore list, and LiveKit's build leaves it out.

## Before you start

1. `npm run check` passes and `git status` is clean.
2. In the [Claude Console](https://platform.claude.com), set a monthly spend limit, and create a new key called `lakshmi-online`. With a key of its own, you can switch off the online Lakshmi without stopping your computer's.
3. In [LiveKit's usage page](https://cloud.livekit.io/projects/p_/settings/quotas), check how much of this month's speech credit is left.

## Step 1: Push to GitHub

The repository is https://github.com/akshay18101997/SarvamAI-Voiceagent. It's public, so anyone can read everything in it, and every earlier version. Search for keys before each push. The steps below are for starting a new one.

1. On [github.com/new](https://github.com/new), create a repository. Choose **Private** or **Public**, and add no README, license or `.gitignore`.
2. In the project folder, with your own address in place of this one:

```
git remote add origin https://github.com/YOUR-NAME/YOUR-REPOSITORY.git
git push -u origin master
```

## Step 2: Make the two new keys

Run these in a terminal of your own, not in the chat with the coding agent. Each prints one key. Keep both in a password manager.

```
uv run python -c "import secrets; print(secrets.token_hex(32))"
uv run python -c "import secrets; print(secrets.token_hex(10))"
```

The first is `AGENT_API_KEY`, and the second is `DESK_PASSCODE`.

## Step 3: Create the Render service

1. Sign in at [dashboard.render.com](https://dashboard.render.com) with GitHub, and let it see this one repository only.
2. Choose **New**, then **Blueprint**, and pick the repository. Render reads `render.yaml`.
3. Check that it says **Free** and **Singapore**. Paste the five values it asks for.
4. Choose **Apply**. The first build takes a few minutes.
5. Open the service and copy its address, at the top of the page. If the name is taken, Render adds a few letters to it.
6. Open `/api/health` on that address. It should say `{"status":"ok"}`.

The page works now, but nobody answers a call until step 4 is done.

## Step 4: Create Lakshmi on LiveKit Cloud

1. Install LiveKit's command line tool: `winget install LiveKit.LiveKitCLI` on Windows, or `brew install livekit-cli` on a Mac. Then open a new terminal.
2. Sign in with `lk cloud auth`. If you have more than one project, `lk project list` marks the default. It must be the one whose keys you gave Render.
3. In the project folder, create a file called `.env.online` in your editor, with these three lines:

```
BACKEND_URL=https://YOUR-ADDRESS.onrender.com
AGENT_API_KEY=the new one from step 2
ANTHROPIC_API_KEY=the lakshmi-online one
```

4. Copy Lakshmi's committed files into a folder of their own, `.lakshmi`. The tool takes any folder with a `package.json` for a Node.js agent, and ours has one for the web app.

```
npm run pack:lakshmi
```

5. Create the agent from that folder. Always name the file, as here. Without it, the tool offers to send your whole `.env`.

```
lk agent create --region ap-south --secrets-file .env.online .lakshmi
```

6. Copy `livekit.toml`, which the tool writes, into the project folder, and commit it. It holds the agent's ID and no key.

```
cp .lakshmi/livekit.toml .
```

7. When `lk agent status` says she's running, delete `.env.online`. LiveKit keeps the values, and never shows them again.

## Add the backup for LiveKit's speech

When LiveKit's free speech runs out, Lakshmi can go on with Deepgram. She asks LiveKit first on every call, so she goes back to it on her own once its credit starts again.

1. Create an account at [console.deepgram.com](https://console.deepgram.com). It comes with $200 of credit. Don't add a card: without one, Deepgram refuses once the credit is used, and never charges you.
2. In the console, create an API key called `lakshmi`.
3. Put it in `.env` as `DEEPGRAM_API_KEY`, and run `npm run check:keys`. It has Deepgram say a sentence and shows what Deepgram heard. The number in it should come back in digits.
4. Put the same line in `.env.online`, and give it to the online Lakshmi. This keeps her other keys, and restarts her. Then delete `.env.online`.

```
lk agent update-secrets --secrets-file .env.online
```

To go back to LiveKit only, delete the key in Deepgram's console. LiveKit's own speech goes on working.

## Step 5: Check it

Open the address, tick the box and start a call. On LiveKit's free plan, Lakshmi can take 10 to 20 seconds to join when nobody has called for a while. After 15 quiet minutes, the page itself takes about a minute to open.

## Put a new version online

1. Commit and push.
2. **Backend, web app, `data/` or `backend/instructions.md`:** on Render, **Manual Deploy**, then **Deploy latest commit**.
3. **`agent/`, the `Dockerfile` or the Python packages:** `npm run pack:lakshmi`, then `lk agent deploy .lakshmi`. It sends the committed files, so commit first.
4. If both changed, deploy the backend first. Lakshmi reads her instructions and the bank's records from it at the start of each call.

On Render's free service, every deploy or restart deletes the saved calls and starts the day's count of calls again.

## See the logs

- **Backend:** on Render, open the service, then **Logs**. The free workspace keeps 7 days.
- **Lakshmi:** `lk agent logs`, or `lk agent logs --log-type=build` if a deploy failed.
- **Each call:** the team's pages, at `/#/desk` on the public address, with `DESK_PASSCODE`.

Our logs hold no names, numbers, words or internet addresses. Lakshmi's have the reply time of each turn, split into its parts. An error shows its type and where it happened, but not its message, because that can quote a customer. When a service refuses, the code and category it gave are there too, such as `APIStatusError 429` and why. Render and LiveKit keep records of their own about connections, which we don't control.

## Go back a version

- **Backend and web app:** on Render, open **Events**, find the last deploy that worked, and choose **Rollback**.
- **Lakshmi, on the free plan:** send the older code again. `git log --oneline` shows the commits.

```
git switch --detach THE-COMMIT
npm run pack:lakshmi
lk agent deploy .lakshmi
git switch master
```

- **Lakshmi, on a paid plan:** `lk agent versions`, then `lk agent rollback --version THE-VERSION`. It's immediate.

## Switch calls off quickly

| What you want | How | What happens |
|---|---|---|
| Everything off, now | On Render, open the service, then **Settings**, then **Suspend** | The whole site stops. Nobody can start a call. A call that's running ends with an apology |
| No new calls, but keep the page | On Render, **Environment**, add `CALLS` with the value `off`, and save it with a deploy | Start call says that calls are switched off. It takes as long as a deploy |
| Stop the spending on Claude | In the Claude Console, disable the `lakshmi-online` key | Lakshmi can't think, so she apologizes and does nothing else |
| Take Lakshmi away for good | `lk agent delete` | It can't be undone. Create her again with step 4 |

**Suspend is the quick one.** To come back, choose **Resume**, or remove `CALLS`.

If a key has leaked, make a new one and replace it on both sides: in Render's **Environment**, and with `lk agent update-secrets --secrets-file .env.online`. A leaked LiveKit key is replaced in LiveKit's project settings, then on Render.

## What it costs

Checked on December 30, 2026. Check again before you pay for anything.

| | Free | Paid |
|---|---|---|
| **Render** | $0. Sleeps after 15 quiet minutes and takes about a minute to wake. Loses the saved calls whenever it restarts or sleeps | $7 a month. Never sleeps. Keeping the calls needs a disk too, at $0.25 per GB a month |
| **LiveKit** | $0. $2.50 of speech a month, which LiveKit puts at about 50 minutes, and then calls need Deepgram or fail until the 1st. Lakshmi takes 10 to 20 seconds to wake. 5 calls at once | From $50 a month. $5 of speech, then you pay for what's used. No waking, and going back a version is immediate. 20 calls at once |
| **Claude** | None | About 1 cent a call with Haiku 5.5 |

- **The speech credit is the one that runs out.** It covers speech to text and the voice. Making another free LiveKit project doesn't help, because they share it.
- **A Deepgram key gets past that limit.** One key covers hearing and the voice. A new account has $200 of credit. Hearing costs $0.0048 a minute and the voice $0.045 per 1,000 characters, which comes to about 3 cents a minute of call. So the credit lasts about 100 hours, or 780 calls of 8 minutes. Deepgram's price page says the credit doesn't expire, and its guide says it does after a year. Checked on December 31, 2026.
- **LiveKit's 1,000 free minutes of Lakshmi's time are the next limit.** That's about 125 calls of 8 minutes a month. Deepgram doesn't help with that one.
- **The most a day can cost:** 30 calls of 8 minutes is 240 minutes. At LiveKit's prices that's about $5.40 of speech on a paid plan. On the free plan LiveKit's part stops at its credit, and Deepgram's would be about $7.60 of its $200.

### Keeping saved calls

The free Render service forgets every saved call when it sleeps or restarts. These are the ways round that. Prices were checked on December 31, 2026.

| | A month | What it takes |
|---|---|---|
| **Stay free, and copy what matters** | $0 | Open a call on the team's page soon after it ends, and press Copy conversation |
| **Render's paid service with a 1 GB disk** | $7.25 | A setting for where the database is kept, and a few seconds offline at each deploy. The site also stops sleeping, so nobody waits a minute for it |
| **A free Postgres database at Neon** | $0 | Moving the backend from SQLite to Postgres, and a new company that holds callers' names and numbers. Neon lists Singapore, not India. The site still sleeps |
| **Render's own Postgres** | $6 and up, or free for 30 days | The same move. The free one is deleted after its 30 days and 14 more |

Render's paid service with a disk is the best of these once the calls matter, because it's the smallest change and it also ends the wait. Until then, staying free is fine for a demo.
