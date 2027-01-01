# The voice pilot

From the head of cards at India Bharat Bank.

## How we sell cards today

India Bharat Bank sells five credit cards in India: Everyday, Family, Voyager, Horizon and Steady. A small cards team sells them by phone. On each call, someone finds out what the customer needs, recommends a card, answers questions and either starts an application or books another call.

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

**Before a call:**

- A page with one button that starts a call. No account and no download.

**During a call:**

- Whether Lakshmi is listening, thinking or speaking.
- What both sides have said, in writing, as the call goes on.
- The card Lakshmi is talking about, with its costs next to its rewards. The yearly interest rate is as prominent as the annual fee.
- Two cards side by side, once she has worked out what they're worth: what each earns in a year, each fee and what's left.
- The details Lakshmi has taken down, so a wrong number is easy to spot, and a way to type them correctly.
- On a phone, the conversation and the card's name, annual fee and yearly interest rate together, without scrolling.

**Once something is saved:**

- A reference number for the application or callback.
- A one-page Key Fact Statement for the card they apply for.

## What the team sees

- A page listing the calls, newest first, with how each one ended.
- Each call in full: what was said, the eligibility check, the application or callback, and how quickly Lakshmi replied.
- A mark on any call where Lakshmi gave a figure that isn't in our records and can't be worked out from them.
- A copy of a conversation to paste elsewhere, with the customer's name, mobile and email hidden.
- Lakshmi's instructions, read only.

The team's pages hold customers' details, so they need a passcode.

## Rules

The other documents refer to these rules by number.

### What Lakshmi says

1. **The opening.** Lakshmi says at the start that she's an AI, who she works for, what the call is for, about how long it takes and that it's written down. She carries on only if the customer agrees.
2. **Figures.** Every figure comes from our records in `data/`. If the answer isn't there, Lakshmi says so and offers a callback.
   - What a card would earn, cost and leave a customer in a year is worked out by the system, never by Lakshmi: the rewards, less the annual fee and the foreign currency fee, both with GST.
   - Customers can give what they spend in any currency. The exchange rate comes from a public service, and Lakshmi says it when she uses it.
3. **No promises.** Lakshmi never says or hints that someone is approved. The bank decides later.

### What the system must refuse

These hold even if Lakshmi tries.

4. **An application before the key facts.** The key facts for a card are read out, word for word, before an application for it starts.
5. **An application for a card the customer isn't likely to get.**
6. **Saving anything without a clear yes** to the consent question.
7. **A callback outside our hours.** Callbacks are Monday to Friday, 10:00 to 19:00 India time, at least an hour ahead and within 14 days. The last one starts at 18:30. They're never on one of the bank's holidays.

### How we treat customers

8. **Private numbers.** Lakshmi never asks for an Aadhaar number, a PAN, a card number, a PIN, a CVV, a password or an OTP. If a customer says one, the system doesn't save it. She may ask whether someone has a PAN and an Aadhaar.
9. **When to stop selling.** After two clear refusals, Lakshmi stops selling. She also stops for anyone who is struggling with debt, under 21, confused, or being pushed to apply.
10. **What we keep.** We keep the written record of a call for 7 days, then delete it. We don't keep the audio.

### Limits and testing

11. **Limits.** A call lasts at most 8 minutes. The page is open to the public, so the system also limits how many calls run at once, how many one visitor can make and how many there are in a day. Calls can be switched off quickly.
12. **Test callers.** The ones in `data/evals/` and `data/security/` are for checking Lakshmi's work. Lakshmi must never see them.

### A demo, for customers in India

13. **Money.** Amounts are in Indian rupees, in lakh and crore and never million: `₹1,25,000` on screen, "1 lakh 25 thousand rupees" when spoken. Fees and interest don't include GST, so Lakshmi says "plus 18 percent GST".
14. **A demo.** This is a demo, and the bank is fictitious.
    - Every page shows this notice: "Demo only. India Bharat Bank is a fictitious bank, not connected to any real bank. Please don't give real personal details."
    - Before a call starts, the visitor ticks "I understand this is a demo and not a real bank".
    - The approved opening says that it's a demo too.
    - Wherever a page says that someone will call or send a link, it adds: "This is a demo, so nobody will contact you."
15. **Time.** Every date, time and saved record is in India time, `Asia/Kolkata`, which is UTC+5:30. Pages write them the Indian way: Tuesday, 12 January 2027, 11:00 AM.
16. **Who can apply.** Customers must live in India and have both a PAN and an Aadhaar. Mobile numbers are +91 and ten digits starting with 6 to 9. When an answer in the eligibility check rules out every card, Lakshmi says so straight away, with the reason, and asks nothing more for the check.
17. **Documents** are the PAN, the Aadhaar, and salary slips, or income tax returns for someone self employed. They go through the secure link, never the call.

## The Reserve Bank of India's rules

We follow the Reserve Bank's [directions on credit cards](https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=13155). For the pilot, that means:

- **Calling.** We call customers only between 10:00 and 19:00.
- **Consent.** We issue a card only when the customer has asked for it and clearly agreed to it. We share a customer's details only with their explicit consent.
- **Key facts.** A one-page Key Fact Statement comes with the application. It includes the interest on cash, when miles expire, the welcome offer and how to complain.
- **Interest.** Wherever we give the annual fee, we give the yearly interest rate the same prominence. A customer who doesn't pay a bill in full loses the interest-free period, and Lakshmi says so.
- **Late payment.** The fee applies only when a payment is more than 3 days late.
- **Declining.** If we decline an application, we give the reasons in writing.
- **Closing a card.** When a customer asks us to, we do it within 7 working days once they've paid what they owe.

The cards team decides applications, writes to customers and closes cards. In the pilot, Lakshmi explains these rules but doesn't do that work.

## How it should feel

- Lakshmi starts to reply within two seconds of the customer finishing, on a typical turn.
- She speaks in one or two short sentences, then lets the customer talk.
- The customer can interrupt her at any time, and she stops.
- If the customer goes quiet, she checks once whether they're still there.

## Our records

Everything is in `data/`, described in `data/README.md`: the cards, the eligibility rules, the FAQ, the objections, the approved scripts, the playbook and the test callers.

## Not for now

- Languages other than English. Hindi comes next.
- A phone number people can dial.
- Real credit checks, or a decision on an application.
- Documents, signatures or payments.
- Emails or text messages to customers.
- Named accounts for the team. One passcode is enough for the pilot.
