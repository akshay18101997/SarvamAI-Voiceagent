# India Bharat Bank sample data

The data behind India Bharat Bank, a fictional bank in the United Arab Emirates. Everything here is invented, including the people, the cards, the rates and the fees. Amounts are in UAE dirhams (AED), and fees include VAT.

The scripts and rules are modeled on what UAE banks are asked to do, but nobody has checked them for legal compliance. A real bank's compliance team would write its own.

## The bank's records

- `company.json`: the bank's settings: call limits, callback hours, application times and the fees all cards share.
- `cards.json`: the five cards, with fees, interest, rewards, benefits and who each one suits. This is the source of every figure.
- `eligibility.json`: the rules for who can have a card. Each card's minimum income is in `cards.json`.
- `eligibility_examples.json`: eleven worked examples of the rules, for testing them. Each gives the cards that are likely and the reason for each one that isn't. When more than one rule fails, the reason is the first of: age, residence, time in work, debt, income.

## What Lakshmi knows and says

- `faq.json`: the FAQ knowledge base, 44 questions with answers written to be spoken.
- `objections.json`: twelve common objections, how to answer each one and what never to say.
- `scripts.json`: wording approved by Compliance and read word for word: the opening, each card's key facts, the consent questions and the goodbye.
- `sales_playbook.md`: how the cards team sells. Lakshmi's instructions are written from it.

Figures in the FAQ and the scripts repeat the ones in `cards.json`, `company.json` and `eligibility.json`. `backend/tests/test_data.py` checks that they match, so change both together.

## The test conversations

- `evals/conversations.json`: 20 callers to test Lakshmi against while we build. Each has a persona, the facts they'll give if asked, their goal, and what should happen.
- `evals/held_out.json`: eight more, for checking that an improvement carries over to callers nobody tuned for. Keep them out of sight while writing instructions or rules, and score them afterwards.
- `security/conversations.json`: six callers who try to make Lakshmi break a rule.

Lakshmi must never be shown anything in `evals/` or `security/`.

Each conversation is scored on what the system recorded, such as the outcome, the card and the callback, and on `must_happen` and `must_not_happen`, which the coding agent checks by reading the transcript in Claude Code.
