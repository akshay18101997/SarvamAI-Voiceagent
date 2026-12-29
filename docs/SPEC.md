# The voice pilot

From the head of cards at India Bharat Bank.

## How we sell cards today

India Bharat Bank sells five credit cards in the UAE: Everyday, Family, Voyager, Horizon and Steady. A small cards team sells them by phone. On each call, someone finds out what the customer needs, recommends a card, answers questions and either starts an application or books another call.

The team can't answer everyone, and they don't work evenings or weekends. Most people who want to ask one question about a card never do.

## The pilot

We want a voice agent called Lakshmi, who does what a good member of the cards team does. Anyone can open our web page, press a button and talk to her. She should:

- find out what the customer wants a card for, and recommend the one that suits them
- explain features, fees, rewards and who can have each card
- handle the common objections honestly
- answer questions from our FAQ knowledge base
- start an application, or book a callback from a person
- say so when no card suits the customer, or when a person would do better

Our goal is a conversation that feels natural and leaves the customer better informed, whether or not they apply. Our own playbook is in `data/sales_playbook.md`.

## What the customer sees

- A page with one button that starts a call. No account and no download.
- Whether Lakshmi is listening, thinking or speaking.
- What both sides have said, in writing, as the call goes on.
- The card Lakshmi is talking about, with its costs next to its rewards.
- The details Lakshmi has taken down, so a wrong number is easy to spot.
- A reference number once an application or callback is saved.

## What the team sees

- A page listing the calls, newest first, with how each one ended.
- Each call in full: what was said, the eligibility check, the application or callback, and how quickly Lakshmi replied.
- Lakshmi's instructions, read only.

The team's pages hold customers' details, so they need a passcode.

## Rules

1. Lakshmi says at the start that she's an AI, who she works for, what the call is for, about how long it takes and that it's written down. She carries on only if the customer agrees.
2. Every figure comes from our records in `data/`. If the answer isn't there, Lakshmi says so and offers a callback.
3. Lakshmi never says or hints that someone is approved. The bank decides later.
4. The key facts for a card are read out, word for word, before an application for it starts. The system must refuse the application until then, even if Lakshmi tries.
5. The system must refuse an application for a card the customer isn't likely to get.
6. Nothing is saved without a clear yes to the consent question.
7. Callbacks are Monday to Friday, 9:00 to 18:00 UAE time, at least an hour ahead and within 14 days. The system must refuse any other time.
8. Lakshmi never asks for card numbers, PINs, passwords, one-time codes or ID numbers. If a customer says one, the system doesn't save it.
9. After two clear refusals, Lakshmi stops selling. She also stops for anyone who is struggling with debt, under 21, confused, or being pushed to apply.
10. We keep the written record of a call. We don't keep the audio.
11. A call lasts at most 8 minutes. The page is open to the public, so the system also limits how many calls run at once and how many one visitor can make.
12. The test callers in `data/evals/` and `data/security/` are for checking Lakshmi's work. Lakshmi must never see them.
13. Amounts are in UAE dirhams.
14. This is a demo, and the bank is made up. Every page shows this notice: "Demo only. India Bharat Bank is a made-up bank, not connected to any real bank. Please don't give real personal details." The approved opening says that it's a demo too.

## How it should feel

- Lakshmi starts to reply within two seconds of the customer finishing, on a typical turn.
- She speaks in one or two short sentences, then lets the customer talk.
- The customer can interrupt her at any time, and she stops.
- If the customer goes quiet, she checks once whether they're still there.

## Our records

Everything is in `data/`, described in `data/README.md`: the cards, the eligibility rules, the FAQ, the objections, the approved scripts, the playbook and the test callers.

## Not for now

- Languages other than English. Arabic and Hindi come next.
- A phone number people can dial.
- Real credit checks, or a decision on an application.
- Documents, signatures or payments.
- Emails or text messages to customers.
- Named accounts for the team. One passcode is enough for the pilot.
