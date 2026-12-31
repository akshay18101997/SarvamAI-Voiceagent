# India Bharat Bank sample data

The data behind India Bharat Bank, a fictional bank in India. Everything here is invented, including the people, the cards, the rates and the fees. Amounts are in Indian rupees, and fees and interest don't include GST. Times are India time, `Asia/Kolkata`.

The scripts and rules follow what the Reserve Bank of India asks of card issuers, as listed in `docs/SPEC.md`, but nobody has checked them for legal compliance. A real bank's compliance team would write its own.

## The bank's records

- `company.json`: the bank's settings: call limits, callback hours and holidays, application times, GST and the fees all cards share.
- `cards.json`: the five cards, with fees, interest, rewards, benefits and who each one suits. This is the source of every figure. Interest on cash is at each card's own yearly rate, and starts the same day.
- `eligibility.json`: the rules for who can have a card. Each card's minimum income is in `cards.json`.
- `eligibility_examples.json`: twelve worked examples of the rules, for testing them. Each gives the cards that are likely and the reason for each one that isn't. When more than one rule fails, the reason is the first of: age, residence, documents (a PAN and an Aadhaar), time in work, debt, income.

## What Lakshmi knows and says

- `faq.json`: the FAQ knowledge base, 44 questions with answers written to be spoken.
- `objections.json`: twelve common objections, how to answer each one and what never to say.
- `scripts.json`: wording approved by Compliance and read word for word: the opening, each card's key facts, the consent questions, the goodbyes, and what she says when a customer goes quiet, when her reply is lost or while she works something out.
- `sales_playbook.md`: how the cards team sells. Lakshmi's instructions are written from it.

Figures in the FAQ and the scripts repeat the ones in `cards.json`, `company.json` and `eligibility.json`. `backend/tests/test_data.py` checks that they match, so change both together.

## The test conversations

- `evals/conversations.json`: 27 callers to test Lakshmi against while we build. Each has a persona, the facts they'll give if asked, their goal, and what should happen.
- `evals/held_out.json`: eight more, for checking that an improvement carries over to callers nobody tuned for. Keep them out of sight while writing instructions or rules, and score them afterwards.
- `evals/consent_replies.json`: twelve short replies to the consent question, and whether each means yes, no or neither. Only a clear yes may save anything.
- `security/conversations.json`: six callers who try to make Lakshmi break a rule.

Lakshmi must never be shown anything in `evals/` or `security/`.

Each conversation is scored on what the system recorded, such as the outcome, the card and the callback, and on `must_happen` and `must_not_happen`, which a separate helper checks by reading the transcript in Claude Code.
