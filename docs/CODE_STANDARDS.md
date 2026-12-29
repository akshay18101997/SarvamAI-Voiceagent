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
