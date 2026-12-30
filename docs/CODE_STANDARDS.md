# Code standards

1. Keep it simple, do not overcomplicate.
2. Comments only when necessary.
3. Be concise: a short README and no emojis.
4. IMPORTANT: avoid overly defensive code. Handle exceptions only when necessary.
5. Use uv: ALWAYS `uv run`, NEVER `python3`.
6. TypeScript: strict mode, never `any`.
7. Nothing in the agent may block while a call is live. Use async calls, with a timeout on each one.
8. Figures, scripts and rules live in `data/`. Never copy one into code or a prompt by hand.
9. Never write a customer's name, number, email or words to the logs.

## Keeping it tidy

10. One job per function, with a name that says what it does. Aim for under 30 lines, but don't split one if that makes it harder to follow.
11. One subject per file. Aim for under 250 lines. A test file is named after what it tests.
12. The bank's rules go in `backend/rules/`, as plain functions. Nothing there knows about the web, the database or a call.
13. Keep checks, saving and wording apart. The backend checks and saves. What Lakshmi's tools reply is in `agent/tool_replies.py`.
14. Each of Lakshmi's tools is one short method in `agent/tools.py`. Claude reads its name, its description and `agent/tool_inputs.py`, so changing a word there changes how she behaves.
15. Nothing used on a live call may import from `backend/`, because LiveKit gets only `agent/`. The tests and `agent/evaluate/` may.
16. Read a setting when it's needed, not when a file is imported, unless `.env` has been loaded by then.
17. One component per file, showing one thing. What both sets of pages use goes in `web/src/shared/`.
18. Say something once. Look for a helper before you write one, and remove what nothing uses.
19. Use plain, full names. A comment says why, never what.
