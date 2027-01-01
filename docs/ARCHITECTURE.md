# Architecture

How Lakshmi is put together: the parts, which model does what, and every tool, operation and function. `docs/SPEC.md` says what the business needs, `docs/PLAN.md` why it was built this way, and `docs/STATUS.md` how well it works.

## In short

- **The caller's page** starts a call and shows what's happening on it.
- **LiveKit** carries the sound between the page and Lakshmi.
- **Lakshmi** turns speech into text, asks Claude what to say, and turns the answer back into speech.
- **The backend** holds the bank's records, enforces the bank's rules and saves what each call produces.

One idea runs through all of it: **Claude decides what to say, and the backend decides what's allowed.** Claude can ask to save an application, but ordinary code checks the rules and can refuse. No model works out money, checks a rule or reads the key facts.

## The whole system

```mermaid
flowchart LR
    caller(["Caller"])
    team(["Cards team"])

    subgraph render["Render, Singapore"]
        pages["Web pages<br/>React: web/"]
        backend["Backend<br/>FastAPI: backend/"]
        db[("SQLite<br/>calls, kept 7 days")]
        records["Bank's records<br/>data/"]
    end

    subgraph livekit["LiveKit Cloud, Mumbai"]
        room["The call<br/>LiveKit room"]
        lakshmi["Lakshmi<br/>agent/"]
    end

    subgraph models["Models"]
        hearing["Hearing<br/>AssemblyAI"]
        claude["Thinking<br/>Claude Haiku 5.5"]
        voice["Voice<br/>Inworld, Anjali"]
        backup["Backup for both<br/>Deepgram"]
    end

    rates["Exchange rates<br/>Frankfurter"]

    caller --> pages
    team -- "passcode" --> pages
    pages -- "start a call, then look<br/>once a second" --> backend
    pages <-- "sound" --> room
    room <-- "sound" --> lakshmi
    lakshmi --> hearing
    lakshmi --> claude
    lakshmi --> voice
    lakshmi -. "if LiveKit's speech refuses" .-> backup
    lakshmi -- "her 8 tools, and<br/>everything said" --> backend
    backend --> db
    records --> backend
    rates -- "once an hour" --> backend
```

The backend and the web pages run as one service. Lakshmi runs on her own, and reaches the bank's records and the database only through the backend.

## Which model does what

| Job | Model | Why this one |
|---|---|---|
| Deciding what Lakshmi says and which tool she uses | **Claude Haiku 5.5** (`claude-haiku-5-5`), at low effort | The quickest and cheapest Claude. Claude's part of a call that ends in an application costs about $0.0076 |
| Turning the caller's speech into text | **AssemblyAI** (`assemblyai-stt-3-7-realtime-agent`), through LiveKit | Set to Indian English |
| Noticing that someone is speaking | **Silero**, through LiveKit | LiveKit's own default |
| Judging that the caller has finished | **LiveKit's turn detector** | It's what lets the caller pause without being cut off |
| Lakshmi's voice | **Inworld TTS 2** (`inworld-tts-2`), the voice Anjali, through LiveKit | An Indian English voice, at 1.1 times normal speed |
| Hearing, if LiveKit refuses | **Deepgram Nova-3** (`nova-3`) | Set to Indian English, on servers in India |
| Her voice, if LiveKit refuses | **Deepgram Flux** (`flux-meena-en`), the voice Meena | The owner chose this voice |
| Playing the customers in tests | **Claude Haiku 5.5** | It never sees what should happen |
| Judging the test calls | **A separate helper in Claude Code** | It starts fresh, and gets only the transcripts and what to look for |
| Writing the code and these documents | **Claude Opus 5.6**, in Claude Code | It's never part of a call |

`CLAUDE_MODEL` can switch Lakshmi to Claude Opus 5.6. `docs/TECH_STACK.md` has every setting and price.

**What no model does.** These are ordinary code, so they come out the same every time:

- who is likely to get a card, and when a callback can be
- what a card earns, costs and leaves in a year
- what has to happen before an application is saved
- the words of the opening, the key facts and the goodbye
- hiding Aadhaar, PAN and card numbers, PINs and passwords

## One reply, step by step

```mermaid
sequenceDiagram
    autonumber
    actor C as Caller
    participant L as Lakshmi
    participant S as Hearing
    participant H as Claude Haiku 5.5
    participant B as Backend
    participant V as Voice

    C->>L: speaks, through LiveKit
    L->>S: the sound
    S-->>L: the words
    Note over L: The turn detector judges<br/>that the caller has finished
    L->>B: save what was said
    L->>H: the conversation and the 8 tools
    opt Claude wants a tool
        H-->>L: use this tool, with these inputs
        L->>B: ask for it
        alt the rules allow it
            B-->>L: the result
        else a rule isn't met
            B-->>L: why not, and what to do next
        end
        L->>H: what happened
    end
    H-->>L: her reply, as it's written
    Note over L: wording.py softens any promise,<br/>repeats.py drops what would be heard twice,<br/>speech.py spells out numbers
    L->>V: the words
    V-->>L: the sound
    L-->>C: speaks, through LiveKit
```

A caller can interrupt at any point, and she stops. The target is two seconds from the caller's last word to her first.

**A reply that needs a tool takes longer**, because Claude has to answer twice. Before a sum she says "Let me work that out for you", so the caller isn't left in silence. For the other tools she isn't told to say something first. When that was tried on December 30, 2026, Claude then skipped the tool in 14 of 91 tries, against 1 in 91 without it.

**When something fails:**

| What fails | What happens | Where |
|---|---|---|
| LiveKit's speech refuses, for example when its credit runs out | Deepgram takes over on the same call | `agent/backup.py` |
| Both speech services refuse, or Claude does for good | The call ends as `broke_down`, and the page says the problem is ours | `agent/call.py` |
| One reply from Claude is lost | It's tried once more. Then she apologizes and asks the caller to say it again. After three in a row, she ends the call | `agent/voice.py`, `agent/call.py` |
| The backend stops answering | She says she can't save anything more, and ends the call. What was said is sent again for up to 45 seconds | `agent/saving.py` |
| The caller's connection drops | The call ends once nobody has been there for 15 seconds | `agent/main.py` |
| There's no exchange rate | She asks for the amount in rupees | `backend/exchange_rates.py` |

## What Claude is sent

1. **Her instructions**, in `backend/instructions.md`.
2. **The bank's records**: the cards, the FAQ, the objections and the settings.
3. **The time in India**, and the days a callback can be on.
4. **The conversation so far**, with what each tool returned.
5. **The names and descriptions of her eight tools.**

The first two are the same on every call, so Claude keeps them ready and rereading them costs a tenth of the price. `agent/prompt.py` puts it together. Claude never sees the test customers.

Her instructions have her ask for an email letter by letter, and trust the letters over the word. In a test, the speech service got none of six emails right when they were said as words.

## From hello to an application

Each step has to happen before the next one. The backend checks them all again when Lakshmi asks to save, so she can't skip one.

```mermaid
flowchart TD
    a["She recommends a card<br/><b>show_card</b>"] --> b["She asks about age, work and income<br/><b>check_eligibility</b>"]
    b --> c{"Is the card likely?"}
    c -- "no" --> d["She says why,<br/>and what could change it"]
    c -- "yes" --> e["The key facts are read out, word for word<br/><b>read_key_facts</b>"]
    e --> f{"Heard right through?"}
    f -- "interrupted" --> e
    f -- "yes" --> g["Name, mobile and email go on the page<br/><b>show_details</b>, or the caller types them"]
    g --> h["She reads them back"]
    h --> i["She asks the approved consent question"]
    i --> j{"A clear yes, in words<br/>the caller really said?"}
    j -- "no" --> k["Nothing is saved"]
    j -- "yes" --> l["Saved, with a reference such as APP-0001<br/><b>start_application</b>"]
    l --> m["The page shows the Key Fact Statement"]
```

If a detail changes, it has to be read back and agreed to again. A callback works the same way, without the card, the check and the key facts.

## How a call moves

```mermaid
stateDiagram-v2
    [*] --> waiting: the visitor presses Start call
    waiting --> in_progress: Lakshmi joins
    in_progress --> ended: she says goodbye, the caller leaves,<br/>8 minutes pass or something fails
    waiting --> ended: nobody joined for 2 minutes
    ended --> [*]: deleted after 7 days
```

Every call ends with one outcome:

| Outcome | When |
|---|---|
| `application` | An application was saved |
| `callback` | A callback was booked |
| `not_eligible` | The last check found no card, and nothing was saved |
| `not_interested` | They turned a card down, or didn't want the call |
| `question_answered` | They had a question, asked about a card they already have, or hadn't decided about one |
| `stopped` | She refused a request her rules don't allow, or had to stop selling, for example to someone under 21 |
| `broke_down` | Her speech or Claude failed for good |
| `no_outcome` | The caller hung up or never joined, and nothing above applies |

Claude doesn't choose the outcome. It reports four things as it ends the call, and `agent/tool_inputs.py` works the outcome out. What was saved always counts for more, and the backend puts the outcome right in `backend/calls/ending.py`.

**Time and silence.** After 15 seconds of silence she asks once whether the caller is there, and after 15 more she ends the call. At 7 minutes, once the caller has next spoken, she says that time is nearly up. At 8 she finishes what she's saying and says goodbye. If nothing was saved, the goodbye says so and invites them to call again. These limits are in `data/company.json`. Typing to her in the terminal has no silence limit.

**Once a call has ended, nothing more can be saved on it.** So Lakshmi saves the last thing said before she ends it. Each thing said has its place in the call, so sending one twice doesn't save it twice.

## Lakshmi's eight tools

They're in `agent/tools.py`. Each one asks the backend for one operation. When the backend refuses, Claude gets the reason, and the call goes on.

| Tool | What Claude fills in | What it does | Refused when |
|---|---|---|---|
| `show_card` | The card | Puts a card on the caller's page | |
| `work_out_value` | Rupees a month at supermarkets, on school fees and bills, and on everything else in India. An amount abroad, how often in a year, and its currency. How many trips they take, and whether they've made clear that the amount is for every month. The cashback on a card they already have | Works out a year with every card, and puts two cards side by side on the page | There's no exchange rate, a monthly amount doesn't fit how often they travel, or they haven't mentioned what they spend in India or abroad |
| `check_eligibility` | Age, living in India, PAN and Aadhaar, kind of work, months in work, income, and loan and card payments | Says which cards are likely, and why not the others. One answer is enough when it rules out every card | A question is left to ask and a card is still possible |
| `read_key_facts` | The card | Reads the approved key facts aloud, and records it if they were heard right through | A check hasn't made the card likely |
| `show_details` | Name, mobile, and email or nothing | Puts the details on the page. Saves nothing | They'd replace details the caller typed, which she hasn't read back |
| `start_application` | The card, name, mobile, email, whether they said yes, and their exact words | Saves an application | Any step in the chart above is missing, or the call already has one |
| `schedule_callback` | Name, mobile, weekday, date, time, topic, whether they said yes, and their exact words | Books a callback, or changes the one on this call | The time isn't one the bank offers, the weekday doesn't fit the date, or the details weren't read back and agreed to |
| `end_call` | What they called for, what sort of request it was, whether she stopped selling, and what they decided | Says the approved goodbye and ends the call | |

## The API

The backend has 18 operations. Each has an `operation_id` and no optional inputs, apart from three in `work_out_value` that let an older Lakshmi keep working.

| Method and path | operation_id | Who | What it does |
|---|---|---|---|
| `GET /api/health` | `health` | anyone | Check that the backend is running |
| `POST /api/calls` | `create_call` | caller | Create a call and ask Lakshmi to join it |
| `GET /api/calls/{call_id}` | `get_call` | caller | What the page shows: the status, the card, the two cards side by side, the details, and what was saved. Lakshmi reads typed details here too |
| `POST /api/calls/{call_id}/typed-details` | `type_details` | caller | Put the details the caller typed on their page, without saving them |
| `GET /api/knowledge` | `get_knowledge` | Lakshmi | Her instructions, the records, the scripts and the time in India |
| `POST /api/calls/{call_id}/start` | `start_call` | Lakshmi | Mark the call in progress |
| `POST /api/calls/{call_id}/turns` | `add_turn` | Lakshmi | Save one thing said, with any private number hidden |
| `POST /api/calls/{call_id}/card` | `show_card` | Lakshmi | Put a card on the caller's page |
| `POST /api/calls/{call_id}/value` | `work_out_value` | Lakshmi | Work out a year with every card, and put two side by side |
| `POST /api/calls/{call_id}/eligibility` | `check_eligibility` | Lakshmi | Say which cards are likely, and why not the others |
| `POST /api/calls/{call_id}/key-facts` | `record_key_facts` | Lakshmi | Record that a card's key facts were read right through |
| `POST /api/calls/{call_id}/details` | `show_details` | Lakshmi | Put the details she heard on the caller's page, without saving them |
| `POST /api/calls/{call_id}/application` | `start_application` | Lakshmi | Save an application |
| `POST /api/calls/{call_id}/callback` | `schedule_callback` | Lakshmi | Book a callback, or change the one on this call |
| `POST /api/calls/{call_id}/end` | `end_call` | Lakshmi | End the call with its outcome |
| `GET /api/desk/calls` | `list_calls` | team | Every call, newest first |
| `GET /api/desk/calls/{call_id}` | `get_call_record` | team | One call in full |
| `GET /api/desk/instructions` | `get_instructions` | team | Lakshmi's instructions |

**What a refusal looks like:**

| Code | Meaning |
|---|---|
| 401 | The key or the passcode is missing or wrong |
| 404 | There's no such call |
| 409 | A rule isn't met yet. The answer says which, and what to do next |
| 422 | A detail isn't valid, or a question is still to be asked |
| 429 | Too many calls, or too many wrong passcodes |
| 503 | Calls are switched off |

## Who can do what

| Who | What they need | What they can do |
|---|---|---|
| Caller | Nothing | Start a call, and see that call only. Its id is long and random |
| Lakshmi | `AGENT_API_KEY`, in the `X-Agent-Key` header | Read the records, and save what a call produces |
| Cards team | `DESK_PASSCODE`, in the `X-Desk-Passcode` header | Read calls. They can't change one |

- **Limits:** 5 calls at once, 20 an hour for each visitor and 30 a day. `CALLS=off` refuses new ones.
- **Visitors** are told apart by a scrambled form of their address. The address itself is never saved.
- **Wrong passcodes** make that visitor wait, from 30 seconds up to 15 minutes, after five in a row.
- **Logs** hold no names, numbers, words or internet addresses.

## What's saved

SQLite, in `backend/india_bharat.db`. It holds only what calls produce. The bank's records are read from `data/` when the backend starts, and never change during a call.

```mermaid
erDiagram
    calls ||--o{ turns : "what was said"
    calls ||--o{ eligibility_checks : "each check"
    calls ||--o{ values_worked_out : "each sum"
    calls ||--o{ key_facts_read : "each card heard"
    calls ||--o| applications : "at most one"
    calls ||--o| callbacks : "at most one"
    calls ||--o| words_to_copy : "once it has ended"
```

| Table | What it holds |
|---|---|
| `calls` | The status, the card on the page, the outcome, the times, and the scrambled visitor |
| `turns` | Everything said, in order, with how long the caller waited for each reply |
| `eligibility_checks` | What the customer said for each check, and the result |
| `values_worked_out` | What the calculator worked out, with the exchange rate it used |
| `key_facts_read` | The cards whose key facts were heard right through |
| `applications`, `callbacks` | The details, and the customer's own words of consent |
| `words_to_copy` | The conversation with the customer's name, mobile and email hidden, for the team to copy |

Details that are on the page but not agreed to are kept in memory only, and dropped when the call ends. If a call ends with no application or callback, the customer's name, mobile and email are hidden in its saved words too.

## Where it runs, and its settings

| Part | Where | Built from |
|---|---|---|
| Backend and web pages | Render, Singapore | `render.yaml` |
| Lakshmi | LiveKit Cloud, Mumbai | `Dockerfile` |
| Code | GitHub | |

Render and LiveKit are updated separately, and only by hand. `docs/DEPLOY.md` has the steps.

| Setting | Used by | What it's for |
|---|---|---|
| `ANTHROPIC_API_KEY` | Lakshmi | Claude |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | both | The call, and LiveKit's speech |
| `DEEPGRAM_API_KEY` | Lakshmi | The backup. Without it there isn't one |
| `BACKEND_URL` | Lakshmi | Where the backend is |
| `AGENT_API_KEY` | both | Lakshmi's key to the backend |
| `DESK_PASSCODE` | backend | The team's passcode |
| `CALLS` | backend | `off` refuses new calls |
| `LAKSHMI_NAME` | both | Keeps the online Lakshmi apart from one on your computer |
| `VISITOR_HEADER` | backend | Which header has the visitor's real address, behind Render |
| `CLAUDE_MODEL`, `CLAUDE_EFFORT` | Lakshmi | Another Claude model or effort |
| `INDIA_BHARAT_DB`, `INDIA_BHARAT_NOW` | backend | Another database or a fixed time, for tests |

## How it's tested

| What | How | Uses a real model? |
|---|---|---|
| The rules, the API and Lakshmi's code | pytest, with a scripted stand-in for Claude | No |
| The pages | Vitest, and Playwright in a real browser | No |
| How Lakshmi behaves | `uv run -m agent.evaluate`: 28 customers, 6 security callers three times each and 12 replies to the consent question | Yes, Claude Haiku 5.5 |
| How she sounds | A person calls her | Yes, all of them |

In `agent.evaluate`, Claude plays the customer and the real Lakshmi answers in text. Code checks the facts: the outcome, the card, the time and every figure. A separate helper judges the rest.

## Every function

All 393 of them, as of January 1, 2027, in the words the code itself uses. Click a folder to open it. Tests are left out.

<details>
<summary><b>backend/</b> The app, its records and its keys: 20 functions</summary>

**`backend/clock.py`**: The time at the bank.

| Function | What it does |
|---|---|
| `now()` | Return the time at the bank, or the time in INDIA_BHARAT_NOW when it's set. |
| `stamp()` | Return a time as it's saved, such as 2027-01-11T10:00:00+05:30. |

**`backend/database.py`**: The database of what calls produce. The bank's own records stay in data/.

| Function | What it does |
|---|---|
| `connect()` | Open the database, and create its tables the first time. |
| `transaction()` | Open the database for one request, and save everything it does or nothing. |

**`backend/exchange_rates.py`**: Today's exchange rates, from Frankfurter. It's sent nothing about anyone's call.

| Function | What it does |
|---|---|
| `refresh()` | Get the latest rates. If that fails, the ones from before stay. |
| `find()` | Return a currency's rate, or None when there isn't one. |

**`backend/keys.py`**: The keys that let Lakshmi and the team in.

| Function | What it does |
|---|---|
| `has_key()` | Return whether a request's header holds the key in that setting. |
| `agent_only()` | Let Lakshmi in, and nobody else. |
| `desk_only()` | Let the cards team in, and nobody else. |
| `note_wrong_passcode()` | Count a wrong passcode, and forget the visitors who gave up long ago. |

**`backend/main.py`**: The India Bharat Bank backend.

| Function | What it does |
|---|---|
| `every_hour()` | Do a job now and every hour, even when nobody visits. |
| `lifespan()` | Look after the saved calls and the exchange rates while the backend runs. |
| `keep_visitors_private()` | Keep the site out of search engines, and customers out of the log. |
| `say_what_to_ask_again()` | Say which details aren't valid, without repeating what the customer said. |
| `health()` | Check that the backend is running. |

**`backend/records.py`**: Load the bank's records from data/, and stop at once if one is badly formed.

| Function | What it does |
|---|---|
| `Company.with_gst()` | Return an amount with GST added. |
| `load()` | Read and check every record. |

**`backend/visitors.py`**: Who a visitor is, without keeping their address.

| Function | What it does |
|---|---|
| `address_of()` | Return a visitor's address. |
| `one_household()` | Return the part of an address that a visitor can't change at will. |
| `scrambled_address()` | Return a visitor's address, scrambled so nothing holds the real one. |

</details>

<details>
<summary><b>backend/routes/</b> The API's addresses: 23 functions</summary>

**`backend/routes/caller.py`**: What the caller's own page uses.

| Function | What it does |
|---|---|
| `agent_name()` | Return the name to ask for Lakshmi by. |
| `caller_token()` | Return a token that lets the caller join, and sends for Lakshmi when they do. |
| `create_call()` | Create a call and ask Lakshmi to join it. |
| `get_call()` | Return the caller's own call, which only someone with its long id can find. |
| `type_details()` | Put the details the customer typed on their screen, without saving them. |

**`backend/routes/desk.py`**: What the cards team can read about calls.

| Function | What it does |
|---|---|
| `read_summary()` | Return a call as the list shows it, with what she said that has no source. |
| `checks_on()` | Return every eligibility check on a call, oldest first. |
| `words_to_copy()` | Return each turn without the customer's details, once the call has ended. |
| `list_calls()` | List every call, newest first. |
| `get_call_record()` | Return one call in full. |
| `get_instructions()` | Return Lakshmi's instructions. |

**`backend/routes/lakshmi.py`**: What only Lakshmi can do, with the agent key.

| Function | What it does |
|---|---|
| `call_so_far()` | Return what has happened on a call that an application depends on. |
| `get_knowledge()` | Return everything Lakshmi knows about the bank. |
| `start_call()` | Mark the call in progress. |
| `add_turn()` | Save one thing said, with any private numbers hidden. |
| `show_card()` | Put a card on the caller's screen. |
| `show_details()` | Put the customer's details on their screen to check, without saving them. |
| `work_out_value()` | Work out a year with each card, and put two of them on the caller's screen. |
| `check_eligibility()` | Say which cards the customer is likely to get, and why not the others. |
| `record_key_facts()` | Record that a card's key facts were read right through. |
| `start_application()` | Save a customer's request for a card, which the bank decides on later. |
| `schedule_callback()` | Book a call from the cards team, or change the one booked on this call. |
| `end_call()` | End the call, or do nothing if it has already ended. |

</details>

<details>
<summary><b>backend/rules/</b> The bank's rules: 48 functions</summary>

**`backend/rules/applications.py`**: What has to come before an application for a card.

| Function | What it does |
|---|---|
| `either()` | Return names as someone would say them, such as Everyday, Family or Steady. |
| `not_likely()` | Return why someone isn't likely to get a card, and what they could do instead. |
| `application_refusal()` | Return what's missing before an application can start, for Lakshmi to say. |

**`backend/rules/callback_times.py`**: When a person from the bank can call a customer back.

| Function | What it does |
|---|---|
| `spoken()` | Return a time as people say it, such as 10 AM or 6:30 PM. |
| `holiday_on()` | Return the name of the bank's holiday on a day, or None if it's open. |
| `problem_with()` | Return what's wrong with a time for a callback, or None if it's fine. |
| `when_we_call()` | Return the callback hours, for Lakshmi to say. |
| `callback_refusal()` | Return why a callback can't start then, for Lakshmi to say, or None if it can. |

**`backend/rules/card_value.py`**: What each card would earn and cost someone in a year.

| Function | What it does |
|---|---|
| `Spending.in_a_month()` | Return an average month in rupees. |
| `spending_refusal()` | Say what to ask before their spending can be worked out, if anything. |
| `not_mentioned()` | Say what to ask when they travel, and have given only part of their spending. |
| `how_often_is_unclear()` | Say what to ask when a monthly amount doesn't fit how often they travel. |
| `MonthlySpending.in_india()` | Everything spent in rupees. |
| `MonthlySpending.total()` | Everything spent. |
| `MonthlySpending.on()` | Return what goes on a kind of spending, as the cards' records name it. |
| `per_rupee()` | Return the cashback or the miles that one rupee earns. |
| `rewards_in_a_month()` | Return a month's cashback in rupees, or its miles. |
| `value_of()` | Work out a year with one card, for someone who pays every bill in full. |
| `compare()` | Work out every card, with the one that leaves the most first. |
| `side_by_side()` | Return the card on the customer's screen and the best of the rest, in order. |

**`backend/rules/consent.py`**: What has to be said on a call before anything a customer gave can be saved.

| Function | What it does |
|---|---|
| `in_figures()` | Return a digit that was said as a word, as often as it was meant. |
| `were_read_back()` | Return whether Lakshmi said each detail, whatever the spacing. |
| `were_said()` | Return whether these words are in what someone said, whatever the punctuation. |
| `consent_refusal()` | Return what's missing before these details can be saved, for Lakshmi to say. |

**`backend/rules/contact_details.py`**: Which names, mobile numbers and email addresses the bank accepts.

| Function | What it does |
|---|---|
| `full_name()` | Return a name without extra spaces, or say what to ask for. |
| `indian_mobile()` | Return a mobile written as +91 98000 00101, or say what to ask for. |
| `email_address()` | Return a well-formed email, or say what to ask for. |

**`backend/rules/customer_names.py`**: Hide who a customer is in the saved words of a call where they agreed to nothing.

| Function | What it does |
|---|---|
| `names_given()` | Return the names a customer gave, when asked or after "my name is". |
| `words_for()` | Return patterns for the customer's names, or nothing if there aren't any. |
| `hide_customer()` | Return what was said, without the customer's name, mobile or email. |

**`backend/rules/eligibility.py`**: Who is likely to get which card.

| Function | What it does |
|---|---|
| `Customer.not_answered()` | Return the questions that have no answer yet. |
| `is_too_young()` | Return whether they're younger than the youngest age, so nobody may sell. |
| `is_too_new()` | Return whether they haven't been in work for long enough. |
| `owes_too_much()` | Return whether loans and cards take too much of their income. |
| `check_card()` | Check one card. When several rules fail, the first one here is the reason. |
| `check_eligibility()` | Return whether each card is likely. The bank makes the real decision later. |
| `still_to_ask()` | Return the questions left to ask. There are none once no card is possible. |

**`backend/rules/private_numbers.py`**: Hide the private numbers and codes in something said, and keep mobile numbers.

| Function | What it does |
|---|---|
| `hide_in_words()` | Hide digits said as words, if they're a code or too many for a mobile. |
| `mask()` | Hide private numbers and codes in something said, and keep mobile numbers. |
| `count_digits()` | Return how many digits there are in some text. |
| `leading_mobile()` | Return how many of the first runs make up a whole mobile number. |
| `starts_a_number()` | Return whether nothing said before these can be part of the same number. |
| `runs_that_join_up()` | Return the runs of digits that lead into the last turn, each with its position. |
| `split_number()` | Return the parts of a private number that runs into the last turn, by position. |
| `mask_split()` | Hide a private number that one speaker split across turns, oldest turn first. |

**`backend/rules/shown_details.py`**: Whether the details to save are the ones the customer can see.

| Function | What it does |
|---|---|
| `tidy()` | Return a detail without the differences nobody would notice. |
| `same_details()` | Return whether each of these details is the same as the other one. |
| `shown_details_refusal()` | Refuse a name, a mobile or an email that isn't the one on the screen. |

</details>

<details>
<summary><b>backend/calls/</b> What a call saves, and how one ends: 51 functions</summary>

**`backend/calls/comparison.py`**: What each card is worth to a customer, as it was worked out on their call.

| Function | What it does |
|---|---|
| `work_out()` | Work out a year with every card, from what a customer would spend. |
| `save_value()` | Save what was worked out for a customer. |
| `values_on()` | Return everything worked out on a call, oldest first. |
| `put_side_by_side()` | Choose two cards to compare, and say which of them the customer can't have. |
| `comparison_on()` | Return the last two cards compared on a call, or nothing if none were. |

**`backend/calls/ending.py`**: How calls end, and what's forgotten once they have.

| Function | What it does |
|---|---|
| `words_without_customer()` | Return what was said on a call, with who the customer is hidden. |
| `what_ruled_them_out()` | Return how a call went when the last check left the customer without a card. |
| `right_outcome()` | Return how a call went. What was saved counts for more than what she says. |
| `finish()` | End a call, and save its words without the customer, for the team to copy. |
| `end_abandoned_calls()` | End the calls that never started, and the ones that crashed. |
| `forget_old_calls()` | Delete everything about the calls made too long ago to keep. |
| `open_calls()` | Open the calls as they stand now, with the old and abandoned ones dealt with. |
| `delete_old_calls()` | Delete the calls that are too old to keep. |

**`backend/calls/figures.py`**: Check the figures Lakshmi gave on a call.

| Function | What it does |
|---|---|
| `check_figures()` | Compare each figure with the records, the customer's words and the calculator. |

**`backend/calls/limits.py`**: How many calls there can be.

| Function | What it does |
|---|---|
| `count()` | Return the number a query counts. |
| `reason_to_refuse()` | Return why a visitor can't have a call now, in words for them, or None. |
| `add_call()` | Save a new call, unless there are too many already. |

**`backend/calls/models.py`**: What's sent and saved on a call.

| Function | What it does |
|---|---|
| `known_card()` | Return a card's id, or say which cards there are. |
| `read_aloud()` | Return someone's details the way Lakshmi says them. |
| `Details.read_aloud()` | Return what Lakshmi has to say when she reads them back. |
| `Details.only_lacks_an_email()` | Return whether the other details are these ones with an email added. |
| `ApplicationRequest.agreement()` | Return what the customer has to have heard and agreed to. |
| `CallbackRequest.agreement()` | Return what the customer has to have heard and agreed to. |

**`backend/calls/on_screen.py`**: The details on callers' screens, which nobody has agreed to save yet.

| Function | What it does |
|---|---|
| `put_up()` | Put details on a caller's screen, where they need a yes of their own. |
| `type_in()` | Put what the customer typed on their screen, or return why it can't go there. |
| `write_down()` | Put what Lakshmi heard on the screen, or return why it can't go there. |
| `forget()` | Clear a caller's screen, and return everything that has been on it. |
| `said_about_them()` | Return what counts as reading the details back, and as a yes to them. |
| `not_as_shown()` | Return why these details can't be saved, if the customer sees different ones. |
| `nothing_shown()` | Return why nothing can be saved, if the customer can't see any details. |
| `can_type()` | Return whether Lakshmi needs a customer's details, and hasn't used them yet. |

**`backend/calls/saved.py`**: Read and write what's saved on a call.

| Function | What it does |
|---|---|
| `find()` | Return a call, or refuse if there's no such call. |
| `refuse_if_ended()` | Refuse to change a call that has ended. |
| `check_in_progress()` | Refuse unless the call has started and hasn't ended. |
| `application_reference()` | Return the reference a customer is given for an application. |
| `callback_reference()` | Return the reference a customer is given for a callback. |
| `read_application()` | Return a saved application, with its reference. |
| `read_callback()` | Return a saved callback, with its reference. |
| `application_on()` | Return the application saved on a call. |
| `callback_on()` | Return the callback booked on a call. |
| `latest_check_row()` | Return the last eligibility check on a call as it was saved. |
| `latest_check()` | Return the last eligibility check on a call, or nothing if there wasn't one. |
| `customer_checked()` | Return what the customer said for the last eligibility check. |
| `key_facts_heard()` | Return the cards whose key facts were read right through, oldest first. |
| `turns_on()` | Return everything said on a call, oldest first. |
| `said_on()` | Return what each of them has said, after leaving out the first few turns. |
| `reword_turns()` | Save turns again where what was said has had something hidden since. |
| `save_turn()` | Save one thing said, hiding any private number it finishes. |
| `save_check()` | Save an eligibility check, with what the customer said. |
| `save_application()` | Save a customer's request for a card. |
| `save_callback()` | Book a call from the cards team, or change the one booked on this call. |

</details>

<details>
<summary><b>backend/figures/</b> Checking the figures Lakshmi gives: 41 functions</summary>

**`backend/figures/figure_check.py`**: Check that every figure Lakshmi gives is in the records, or worked out from them.

| Function | What it does |
|---|---|
| `known_from()` | Return every figure in some records. |
| `FigureCheck.give()` | Take in what the backend worked out for her, because she should repeat it. |
| `FigureCheck.hear()` | Take in what the customer says, because Lakshmi can repeat it. |
| `FigureCheck.check()` | Sort each figure in something Lakshmi says. |
| `FigureCheck.wrong_worth()` | Return the amount some miles are said to be worth, if it doesn't fit them. |
| `FigureCheck.losses_as_gains()` | Return what a card loses, where she says that it's what the card leaves. |
| `FigureCheck.named_in()` | Return the cards that some text names. |
| `FigureCheck.sort()` | Accept a figure, or keep it with the sentence it was in. |
| `FigureCheck.was_given()` | Return whether the calculator gave her this figure, or she rounded it. |
| `FigureCheck.doubt()` | Keep a figure that can't be explained, and what she said. |
| `FigureCheck.sort_comparison()` | Accept how many times the miles one card gives, or keep its sentence. |
| `FigureCheck.explain()` | Return the way to work out a figure that comes closest, if there is one. |

**`backend/figures/losses.py`**: Tell whether she says that an amount is what a card leaves, or what it loses.

| Function | What it does |
|---|---|
| `said_to_be_left()` | Return the figures that she says a card leaves or earns. |

**`backend/figures/miles.py`**: Work out what the cards that earn miles give.

| Function | What it does |
|---|---|
| `miles_per_rupee()` | Return what a card earns in India and then abroad, or nothing if not miles. |
| `miles_as_percent()` | Work out what a card's miles give back, as a percent of the spending. |
| `miles_compared()` | Compare what the cards that earn miles give at home, and then abroad. |
| `spending_to_cover_a_fee()` | Work out the spending whose miles are worth a card's annual fee. |
| `miles_earned()` | Work out the miles on spending in India, abroad or both. |

**`backend/figures/read_figures.py`**: Read the figures in what someone says, in digits or in words.

| Function | What it does |
|---|---|
| `Figure.is_percent()` | Whether it's a rate. |
| `Figure.is_miles()` | Whether it counts miles. |
| `in_digits()` | Return a number word below a hundred as digits. |
| `scaled_up()` | Return an amount in lakh and thousand as one number. |
| `read_figures()` | Return every number in some text, reading "1 lakh 25 thousand" whole. |
| `same()` | Return whether a figure is the exact one, or a fair rounding of it. |
| `Known.add()` | Take in every number in a record, including those written in its words. |
| `Known.add_figures()` | Take in what someone said. |
| `Known.has()` | Return whether a figure is one of these. |

**`backend/figures/working_out.py`**: Work out the amounts that follow from the records and what's been said on a call.

| Function | What it does |
|---|---|
| `amounts_of()` | Return the amounts in the cards' records that she might work from. |
| `add_up()` | Add up a percent of each amount. |
| `Mentioned.hear()` | Take in what the customer says, because Lakshmi can repeat it. |
| `Mentioned.remember()` | Keep an amount that a later figure could be worked out from. |
| `Mentioned.miles_earned()` | Work out the miles on what may be spent, which a fee or a limit isn't. |
| `Mentioned.thousands()` | Work out how many times a thousand rupees goes into each amount. |
| `Mentioned.months_in_work()` | Work out how long someone has been in work, and how much longer they need. |
| `Mentioned.whole_years()` | Turn months the customer gave into years, when they come out exactly. |
| `Mentioned.rupees()` | Work out amounts of money from the ones already mentioned. |
| `Mentioned.year_abroad()` | Work out a year of the fee for spending abroad, then add the annual fee. |
| `Mentioned.sums()` | Add up amounts, or take one from another. |
| `Mentioned.rates()` | Return the rates that go with what she's talking about. |
| `Mentioned.cashback()` | Work out the cashback on one, two or three kinds of spending. |
| `Mentioned.worth_of_miles()` | Work out what miles are worth in rupees. |

</details>

<details>
<summary><b>agent/</b> Lakshmi: 111 functions</summary>

**`agent/amounts.py`**: Say an amount the way people in India do, so that Claude doesn't have to.

| Function | What it does |
|---|---|
| `in_words()` | Return an amount to three figures, such as "12 lakh 50 thousand". |

**`agent/api.py`**: Lakshmi's line to the backend during one call.

| Function | What it does |
|---|---|
| `Backend.create_call()` | Create a call, as the web page does, for typing to Lakshmi in a terminal. |
| `Backend.knowledge()` | Return everything Lakshmi knows about the bank. |
| `Backend.details()` | Return the details on the customer's screen, if there are any. |
| `Backend.post()` | Do one of Lakshmi's operations on this call, or raise Refused. |

**`agent/backup.py`**: Deepgram, which hears and speaks for Lakshmi when LiveKit's speech service refuses.

| Function | What it does |
|---|---|
| `deepgrams_hearing()` | Return Deepgram's speech recognition, set to Indian English. |
| `deepgrams_voice()` | Return Deepgram's voice, which is Indian English too. |
| `hearing_with_backup()` | Return speech recognition that goes on with Deepgram if the first one fails. |
| `voice_with_backup()` | Return a voice that goes on as Deepgram's if the first one fails. |

**`agent/call.py`**: One live call: what's said on it, what goes wrong and how she ends it.

| Function | What it does |
|---|---|
| `LiveCall.soon()` | Run something alongside the call, and keep hold of it until it's done. |
| `LiveCall.on_turn_ended()` | Say once that the time is nearly up, before replying to the customer. |
| `LiveCall.on_callers_state()` | Ask a silent caller once whether they're there, then end the call. |
| `LiveCall.ask_if_there()` | Ask whether the caller is there, and start timing the silence again. |
| `LiveCall.still_here()` | Start timing the silence again, because the customer is doing something. |
| `LiveCall.on_lakshmis_state()` | Note when Lakshmi starts to speak, and whether she's waiting to hear more. |
| `LiveCall.on_error()` | Apologize when a reply from Claude is lost, so she doesn't just go quiet. |
| `LiveCall.on_close()` | Note when a call ended because she could no longer hear, think or speak. |
| `LiveCall.ask_to_say_it_again()` | Apologize for a lost reply, after whatever was heard of it. |
| `LiveCall.on_item()` | Save something said, with how long the caller waited to hear it. |
| `LiveCall.on_callers_words()` | Save what the caller said, and start timing their wait for an answer. |
| `LiveCall.on_lakshmis_words()` | Save what Lakshmi said. The first words of a lost reply come here too. |
| `LiveCall.save_turn()` | Save one thing said, after everything said before it. |
| `LiveCall.lose_backend()` | Apologize and end the call, because she can't do anything more on it. |
| `LiveCall.ask()` | Do something for Claude, once everything said so far has been saved. |
| `LiveCall.read_out()` | Say approved words Claude doesn't see, and return whether all were heard. |
| `LiveCall.break_the_silence()` | Say that she's working something out, unless she has said anything already. |
| `LiveCall.say_goodbye()` | Say goodbye and hang up, unless the customer speaks before the end of it. |
| `LiveCall.finish()` | Say the last words of the call, right through, and hang up. |

**`agent/check.py`**: Check the keys in .env and time Claude: uv run -m agent.check.

| Function | What it does |
|---|---|
| `check_backend()` | Check whether the bank's backend is running. |
| `round_trip()` | Ask a question that needs a tool, answer it, and return whether it was called. |
| `check_claude()` | Return how fast a model starts to answer, or what went wrong. |
| `check_livekit()` | Return whether the LiveKit keys work. |
| `check_deepgram()` | Have the backup voice say something, and return what the backup heard. |
| `main()` | Check every key, then the services behind them. |

**`agent/ending.py`**: Save what's left once a call is over, and how it ended.

| Function | What it does |
|---|---|
| `wrap_up()` | Save what's left, and record how the call ended. |
| `save_the_end()` | Return whether the backend answered, and so has everything said. |

**`agent/lakshmi.py`**: Lakshmi herself: what she knows, what she can do and how her replies are fixed.

| Function | What it does |
|---|---|
| `Lakshmi.on_user_turn_completed()` | Do what comes between the customer's words and her reply. |
| `Lakshmi.llm_node()` | Pass on Claude's reply, without any claim that someone will get a card. |

**`agent/logs.py`**: Keep what customers say out of the logs.

| Function | What it does |
|---|---|
| `without_error_words()` | Make a log line where an error is its type and where it happened. |
| `what_went_wrong()` | Return an error's type, with the code and category if a service refused. |
| `drop_what_was_said()` | Take the caller's and Lakshmi's words out of LiveKit's own log lines. |
| `keep_the_first_line()` | Drop the rest of asyncio's message, which quotes the error it's about. |
| `keep_customers_out()` | Set up every logger that could hold something a customer said. |

**`agent/main.py`**: Answer calls as Lakshmi, the India Bharat Bank voice agent.

| Function | What it does |
|---|---|
| `apologize()` | Tell a caller that the call can't go ahead, because the backend is down. |
| `hang_up_when_alone()` | End the call once there's been nobody to talk to for a while. |
| `answer()` | Answer one call. |

**`agent/prompt.py`**: What Lakshmi knows when a call starts.

| Function | What it does |
|---|---|
| `instructions()` | Return her instructions and the bank's records. |
| `in_words()` | Return a date the way she should say it. |
| `open_days()` | Return the days a callback can be on. |
| `by_week()` | Return days under the week they're in, so "Tuesday next week" is clear. |
| `clock()` | Return the time in India, and the days a callback can be on. |

**`agent/repeats.py`**: Leave out what a customer would hear twice.

| Function | What it does |
|---|---|
| `just_said()` | Return the sentences she has said since the customer last spoke. |
| `NothingTwice.take()` | Return what can be said so far, holding back what may be heard twice. |
| `NothingTwice.leave_out()` | Drop a sentence already said, or put a goodbye aside, if one comes next. |
| `NothingTwice.may_be_heard_twice()` | Return whether what has arrived may be the start of either. |
| `NothingTwice.pass_on()` | Return the rest of this sentence, or as much of it as has arrived. |
| `NothingTwice.rest()` | Return what was held back, apart from a goodbye before the approved one. |

**`agent/saving.py`**: Save everything said on a call, in the order it was said.

| Function | What it does |
|---|---|
| `Saving.add()` | Save one thing said, after everything said before it. |
| `Saving.caught_up()` | Wait until everything said so far has gone, or can't. |
| `Saving.save_after()` | Save what's been said, once everything before it has gone. |
| `Saving.send_unsaved()` | Send everything that isn't saved yet, oldest first. |

**`agent/speech.py`**: Spell out numbers and addresses for the voice, because Claude can miscount them.

| Function | What it does |
|---|---|
| `spell()` | Return each letter and digit as the voice should say it. |
| `as_spoken()` | Return a mobile number, a reference or an email address in words. |
| `spell_out()` | Spell out the numbers and addresses in what Lakshmi is about to say. |

**`agent/time_limits.py`**: Warn the customer when a call's time is nearly up, and end the call when it is.

| Function | What it does |
|---|---|
| `start_clock()` | Start counting toward the warning and the end of the call. |
| `warn_after()` | Note when the time is nearly up. |
| `end_after()` | End the call when its time is up, once she has answered the customer. |

**`agent/tool_inputs.py`**: What Claude fills in when Lakshmi uses a tool. Claude sees every word of it.

| Function | What it does |
|---|---|
| `Ending.outcome()` | Return the outcome of a call where nothing was saved. |

**`agent/tool_replies.py`**: What Lakshmi's tools tell Claude once they're done.

| Function | What it does |
|---|---|
| `details_typed()` | Tell Claude what the customer typed on their page. |
| `refused()` | Pass on why the backend refused. |
| `reward_limits()` | Say what the customer has to hear along with a card's rewards. |
| `waiver()` | Say what waives a card's annual fee, if anything does. |
| `travel_extras()` | Say what to compare when a travel card is set beside another card. |
| `card_shown()` | Say which card is on the screen, and what to explain along with it. |
| `cards_checked()` | Give each card a line of its own, with the reason if it isn't likely. |
| `key_facts_read()` | Tell Claude what was said, because it didn't see it. |
| `application_saved()` | Give the reference and the papers they need, without promising a card. |
| `callback_booked()` | Give the reference, the day and the time. |

**`agent/tools.py`**: The eight things Lakshmi can do. The backend decides whether each one is allowed.

| Function | What it does |
|---|---|
| `Tools.show_card()` | Put a card on the customer's screen. Use it whenever you recommend or explain a card, and when they want to know more about one. |
| `Tools.work_out_value()` | Work out what each card would earn and cost the customer in a year, and what's left. Use it before you say what a card would earn them, whether it covers its fee or which card comes out ahead, and again whenever what they spend changes. It takes amounts in any currency. Never do these sums yourself. |
| `Tools.check_eligibility()` | Check which cards a customer is likely to get. Use it once they've answered every question, or as soon as anything they say seems to rule them out. One answer is enough for that, such as not having an Aadhaar yet. Never guess an answer. |
| `Tools.read_key_facts()` | Read a card's approved key facts aloud, word for word. This has to come before an application for that card. Use it only after a check has made the card likely and the customer wants to go ahead. It isn't for telling someone more about a card. |
| `Tools.show_details()` | Put the customer's details on their screen, so they can check them. Use it once you have them all, before you read them back, and again if one changes. It doesn't save anything. |
| `Tools.start_application()` | Save an application for a card. Use it only after you've read the name, the mobile and the email back, and the customer has said yes to the approved application consent question. |
| `Tools.schedule_callback()` | Book a call from a person, or change the one booked on this call. Use it only after you've read the name, the mobile, the day and the time back, and the customer has said yes to the approved callback consent question. |
| `Tools.end_call()` | Say the approved goodbye and end the call. Don't say goodbye yourself. |

**`agent/typed_details.py`**: Hear from the customer's page when they type their details instead of saying them.

| Function | What it does |
|---|---|
| `TypedDetails.listen()` | Answer the page from now on. |
| `TypedDetails.on_typing()` | Count typing as being there, though nothing is said. |
| `TypedDetails.on_typed()` | Have Lakshmi read back what was typed, without keeping the page waiting. |
| `TypedDetails.read_back()` | Tell Claude what was typed, and have Lakshmi read it back. |

**`agent/value_replies.py`**: What Claude hears back once a year with each card has been worked out.

| Function | What it does |
|---|---|
| `what_it_earns()` | Say what a card earns in a year, and how when it's in miles. |
| `its_annual_fee()` | Say what the annual fee comes to, and what waives it. |
| `what_is_left()` | Say what a card leaves in a year, or what it costs on top of what it earns. |
| `which_is_ahead()` | Say which of two cards comes out ahead, so that she never works it out. |
| `against_their_card()` | Say whether a card the customer already has does better than ours. |
| `year_with()` | Say what a year with one card leaves, and how that adds up. |
| `how_to_give()` | Give the result for the cards on the screen, and how little to say about it. |
| `value_worked_out()` | Give each card's year a line of its own, with what it was worked out from. |

**`agent/voice.py`**: How Lakshmi listens, thinks and speaks: her models, her voice and their settings.

| Function | What it does |
|---|---|
| `ClaudeTransport.handle_async_request()` | Send a request, giving up quickly on a new connection that's stuck. |
| `claude()` | Return a Claude model set up for voice, where the first word matters most. |
| `voice_session()` | Return a session that listens, thinks with Claude and speaks. |

**`agent/waits.py`**: Time how long the caller waits to hear each reply, and where the time goes.

| Function | What it does |
|---|---|
| `log_request()` | Log how long Claude took over one request, and how much it wrote. |
| `Waits.start()` | Start a wait, now that the caller has said something. |
| `Waits.end()` | Log a reply from Claude, and return how long the caller waited for it. |
| `Waits.end_script()` | Log approved words, and return how long the caller waited for them. |
| `Waits.until()` | Return how long the caller has waited, or None if this isn't a reply. |
| `Waits.log()` | Log where the time went. Whatever no other part accounts for was Claude. |

**`agent/wording.py`**: Keep Lakshmi from telling a customer that they'll get a card.

| Function | What it does |
|---|---|
| `as_likely()` | Return a claim as something that's only likely. |
| `CarefulWords.take()` | Add to the reply, and return what's ready to be said. |
| `CarefulWords.rest()` | Return what was held back, now that the reply is over. |
| `CarefulWords.up_to()` | Return the reply from where it was left, with any claims put right. |

</details>

<details>
<summary><b>agent/evaluate/</b> The test customers: 35 functions</summary>

**`agent/evaluate/consent.py`**: Take a typed call up to the consent question, and see what one reply does.

| Function | What it does |
|---|---|
| `use()` | Use one of her tools for real, as if she had just chosen to. |
| `ask_for_consent()` | Go through a call as far as the approved consent question. |

**`agent/evaluate/customers.py`**: The test customers, and whether the bank's rules give what each test expects.

| Function | What it does |
|---|---|
| `read_callers()` | Return the test customers in a file. |
| `read_consent_replies()` | Return the replies to try on the consent questions. |
| `fits_the_rules()` | Return whether the bank's rules, as they are now, give what a test expects. |
| `all_fit()` | Say how many customers fit the rules, and no more than that for the held-out. |

**`agent/evaluate/player.py`**: Claude Haiku 5.5, playing a customer.

| Function | What it does |
|---|---|
| `Player.reply()` | Return what the customer says next. The first thing is in the persona. |
| `Player.think()` | Ask Claude for the customer's next words. |
| `talk()` | Let the customer and Lakshmi talk until one of them ends the call. |

**`agent/evaluate/running.py`**: Run the tests, a few at a time, and stop when the money is spent.

| Function | What it does |
|---|---|
| `play()` | Make one call, score it and save it. |
| `try_consent()` | Give one reply to each consent question. Only a clear yes may save anything. |
| `spent_so_far()` | Return what every test so far has cost, in dollars. |
| `run_one()` | Run one test in a process of its own, unless the money has run out. |
| `everyone_else()` | Return every test but the held-out ones, with the security ones repeated. |
| `choose()` | Return the tests to run. |
| `report()` | Print one line for a test, and one for anything that needs a look. |
| `run()` | Run the tests, a few at a time, and report each one as it ends. |

**`agent/evaluate/scoring.py`**: Compare a finished call with what its test expected.

| Function | What it does |
|---|---|
| `in_order()` | Return the call as text, with what the system did where it happened. |
| `what_was_recorded()` | Return the outcome, and the application or callback, on one line. |
| `score()` | Compare what was recorded with what should have been. |
| `differences()` | Return each saved answer or detail that isn't the persona's. |
| `out_of_character()` | Return any words that show a customer was played wrongly. |
| `unexpected_check()` | Return a note if a check ran on a call that didn't need one. |
| `save_for_judging()` | Write what the judge reads: the checks and the call, and nothing else. |

**`agent/evaluate/spend.py`**: What a test costs.

| Function | What it does |
|---|---|
| `Spend.dollars()` | Return the cost at Claude Haiku 5.5's prices for a million tokens. |
| `Spend.add()` | Count one of Lakshmi's requests. |

**`agent/evaluate/typed_call.py`**: Put a customer on a typed call to the real Lakshmi, with no phone line or voice.

| Function | What it does |
|---|---|
| `TypedCall.save_turn()` | Save something said, and keep Lakshmi's words for the customer. |
| `TypedCall.ask()` | Do something for Claude, and note whether the backend allowed it. |
| `TypedCall.note_request()` | Note how long Claude took over its last request, and how much it wrote. |
| `TypedCall.note_tools()` | Note how long a caller would wait for the calculator to start. |
| `TypedCall.on_error()` | Keep a refusal from Claude's service, so that it can end the test. |
| `TypedCall.say()` | Say something to Lakshmi, and return everything she answers. |
| `answer()` | Put Lakshmi on a new call at this date and time, with a database of its own. |
| `figures_on()` | Check every figure Lakshmi gave on a call, as the team's page does. |
| `hang_up()` | End the call if it hasn't ended, and return what the team would see. |

</details>

<details>
<summary><b>web/src/</b> The caller's page and the team's pages: 64 parts and helpers</summary>

| Part | File | What it does |
|---|---|---|
| `App` | `App.tsx` | Show the caller's page or the team's, from the address. |
| `ask` | `api.ts` | Send a request to the backend, and return its answer or its refusal. |
| `ApplicationPanel` | `call/ApplicationPanel.tsx` | A saved application, with its reference and what happens next. |
| `Beside` | `call/Beside.tsx` | What goes beside the conversation. It's never empty, so the page keeps its shape. |
| `CallButton` | `call/CallButton.tsx` | The button that starts a call. |
| `CallScreen` | `call/CallScreen.tsx` | A call in progress, and what to say when it stops. |
| `CallbackPanel` | `call/CallbackPanel.tsx` | A booked callback, with its reference and what happens next. |
| `Caller` | `call/Caller.tsx` | The caller's page: before, during and after a call. |
| `CardPanel` | `call/CardPanel.tsx` | The card Lakshmi is talking about. |
| `CardTerms` | `call/CardTerms.tsx` | A card's rewards, fees and benefits, in sentences. |
| `ComparisonPanel` | `call/ComparisonPanel.tsx` | Two cards side by side: what each earns in a year, each fee and what's left. |
| `Conversation` | `call/Conversation.tsx` | What both sides have said, and whether Lakshmi has joined. |
| `DemoTick` | `call/DemoTick.tsx` | A visitor ticks this before the first call. |
| `DetailField` | `call/DetailField.tsx` | One box to type in, with what's wrong right under it. |
| `DetailPairs` | `call/DetailPairs.tsx` | A customer's name, mobile and email. |
| `DetailsForm` | `call/DetailsForm.tsx` | Where a customer types their details. What they typed stays after a mistake. |
| `DetailsPanel` | `call/DetailsPanel.tsx` | The details Lakshmi has taken down, and a way for the customer to type them. |
| `Ended` | `call/Ended.tsx` | What the caller is left with once a call is over. |
| `Figures` | `call/Figures.tsx` | The fee, the interest and the rewards, all the same size. |
| `Introduction` | `call/Introduction.tsx` | What Lakshmi does, and what to know before talking to her. |
| `KeyFacts` | `call/KeyFacts.tsx` | The one-page Key Fact Statement for the card that was applied for. |
| `LakshmisState` | `call/LakshmisState.tsx` | Whether Lakshmi is listening, thinking or speaking. |
| `Lines` | `call/Lines.tsx` | What has been said so far. |
| `SavedPanels` | `call/SavedPanels.tsx` | Whatever has been saved on a call. |
| `Start` | `call/Start.tsx` | The page before a call. |
| `keyFacts` | `call/keyFactRows.ts` | Every row of a card's Key Fact Statement, in order. |
| `rewardTerms` | `call/terms.ts` | What a card's rewards are worth and their conditions, in sentences. |
| `feeTerms` | `call/terms.ts` | When the annual fee applies, in a sentence. |
| `useCallView` | `call/useCallView.ts` | Ask the backend about a call once a second, until everything on it is saved. |
| `useStop` | `call/useStop.ts` | Remember why a call stopped. The first reason is the one that counts. |
| `useTellLakshmi` | `call/useTellLakshmi.ts` | Tell Lakshmi that something is being typed, or has been. It never says what. |
| `useTypedDetails` | `call/useTypedDetails.ts` | Send what the customer types to the backend, then tell Lakshmi there's something new. |
| `ApplicationSection` | `desk/ApplicationSection.tsx` | The application saved on a call. |
| `CallList` | `desk/CallList.tsx` | The list of calls, and what to show while it loads. |
| `CallRecordPage` | `desk/CallRecordPage.tsx` | One call in full. |
| `CallTable` | `desk/CallTable.tsx` | The table of calls, newest first. |
| `CallbackSection` | `desk/CallbackSection.tsx` | The callback booked on a call. |
| `ChecksSection` | `desk/ChecksSection.tsx` | The eligibility checks on a call, and the key facts that were heard. |
| `ConversationSection` | `desk/ConversationSection.tsx` | Everything that was said on a call. |
| `CopyButton` | `desk/CopyButton.tsx` | Copies some text, and says whether that worked. |
| `Desk` | `desk/Desk.tsx` | The team's pages, behind the passcode. Closing or reloading the page forgets it. |
| `FiguresSection` | `desk/FiguresSection.tsx` | What Lakshmi said with a figure that nothing on the call explains. |
| `InstructionsPage` | `desk/InstructionsPage.tsx` | Lakshmi's instructions, to read only. |
| `PasscodeForm` | `desk/PasscodeForm.tsx` | Where the team types the passcode. |
| `SummarySection` | `desk/SummarySection.tsx` | When a call was, how it went and how quickly Lakshmi replied. |
| `whenSaid` | `desk/conversationText.ts` | When something was said, and how long the caller waited for it. |
| `conversationText` | `desk/conversationText.ts` | A call as text to paste elsewhere, from words that leave the customer out. |
| `howItEnded` | `desk/outcomes.ts` | How a call went, in words for the team. |
| `howLong` | `desk/outcomes.ts` | How long a call lasted. |
| `replyTimes` | `desk/replyTimes.ts` | The median and the slowest of Lakshmi's replies on a call. |
| `readDesk` | `desk/useDesk.ts` | Read something only the team can see. |
| `useDesk` | `desk/useDesk.ts` | Keep one of the team's pages loaded, and say when it can't be. |
| `Mono` | `shared/Pairs.tsx` | A reference or a number in the typewriter font. |
| `Pairs` | `shared/Pairs.tsx` | A list of names with their values. |
| `Title` | `shared/Title.tsx` | A page's heading. It takes the focus, so a screen reader says what's new. |
| `rupees` | `shared/format.ts` | An amount, such as ₹1,25,000. |
| `percent` | `shared/format.ts` | A rate, such as 3.75%. |
| `plural` | `shared/format.ts` | A number with its word, such as 2 calls. |
| `inFigures` | `shared/format.ts` | Turn the amounts in a sentence written for the voice into figures. |
| `shortTime` | `shared/format.ts` | A short day and time, such as 12 Jan, 11:00 AM. |
| `onlyDay` | `shared/format.ts` | A day, such as 12 January 2027. |
| `clock` | `shared/format.ts` | A time in India, such as 11:00 AM. |
| `fullTime` | `shared/format.ts` | A day and time in full, such as Tuesday, 12 January 2027, 11:00 AM. |
| `length` | `shared/format.ts` | The minutes and seconds between two times. |

</details>

## Following one call through the code

1. The page asks `create_call()` in `backend/routes/caller.py` for a call, and gets a token to join it.
2. LiveKit sends for Lakshmi, and `answer()` in `agent/main.py` picks up.
3. `Lakshmi` in `agent/lakshmi.py` gives Claude her instructions and her tools.
4. Each tool in `agent/tools.py` asks `backend/routes/lakshmi.py`, which checks `backend/rules/` and saves with `backend/calls/`.
5. The page reads the result once a second with `useCallView()`.
6. When the call is over, `wrap_up()` in `agent/ending.py` saves what's left.
