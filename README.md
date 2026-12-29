# Karchu Vechha

**Say what you bought, in your own language. See where your money went, and what nutrition it bought.**

Built for the **Sarvam Year-End Hackathon 2026**. Track: **Save More Money**.

*Karchu vechha* means "expenses" in Kannada.

<p align="center">
  <img src="docs/chat-demo.gif" width="320" alt="The chat: a spoken question about food for each month, the steps that the app takes, and the answer with a chart">
</p>
<p align="center"><em>A spoken question, the steps, and the answer. Real speed, with a made-up list of spends.</em></p>

## The problem

Many people in India stop writing down small spends, because typing each one into an app takes too long. And a list of amounts does not say much. Did ₹100 of that food buy 10 g of protein, or 100 g?

## What it does

| You say | You get |
|---|---|
| "Milk 54 rupees and two samosas for 60" | Two cards to check. Nothing counts until you confirm it |
| "Yesterday's auto was 120, not 90" | A card with the old and the new price |
| "How much did I spend on food last month?" | The total, and what was counted |
| "Show my spending for each month in a chart" | A chart |
| "Which things do I pay for every month?" | Rent, recharge, gym and so on, with the day |
| "How much protein did 100 rupees buy me?" | Protein for your money, for each food |
| "How much protein was in yesterday's lunch?" | It asks how many pieces or plates, then answers with sources |
| "What does WHO say about salt?" | An answer from the WHO pages, with links |

You can speak **English, Hindi, Kannada, Telugu, Tamil, Malayalam, Marathi, Bengali, Gujarati, Punjabi or Odia**, also mixed in one sentence. When the app asks something, it asks aloud.

### See your spends by time or by category

Pick a month, then see each day or each category with its total. Tap one to see what is in it.

<p align="center">
  <img src="docs/spends-by-time.png" width="280" alt="Spends in December, with a total for each day">
  &nbsp;&nbsp;
  <img src="docs/spends-by-category.png" width="280" alt="Spends in December, with a total and a share for each category">
</p>

### Check nutrition in 11 languages

Choose a language and tap **Check nutrition**. You get the protein and energy in your last 10 food spends, and what 10 g of protein cost you in each food. Code does the sums, so the numbers are the same in every language.

<p align="center">
  <img src="docs/nutrition-languages.png" width="280" alt="Buttons for English and 10 Indian languages, with Kannada chosen">
  &nbsp;&nbsp;
  <img src="docs/nutrition-answer.png" width="280" alt="The answer in Kannada: protein, energy and the price of 10 g of protein for each food">
</p>
<p align="center"><em>All four screenshots use a made-up list of spends.</em></p>

## How it uses Sarvam

| Product | What it does here |
|---|---|
| **Saaras v4** (speech to text) | Hears the person, and finds out the language |
| **Sarvam 105B** (chat with tools) | Reads the words, fills in a plan, and writes the answer |
| **Sarvam Prism** (yes or no, with a score) | Checks each step: is this what they meant, does kebab belong to "food", is the answer right? |
| **Bulbul v4 Flash** (text to speech) | Says the questions aloud, with one voice for each language |

All four are called in one file: [`app/services/sarvam_gateway.py`](app/services/sarvam_gateway.py).

## How it works

The main idea: **the model reads words, Prism checks, and plain code does every sum.**

```mermaid
flowchart TD
    A[You speak] --> B[Saaras v4: words and language]
    B --> C{Sarvam 105B: what do they need?}
    C -->|a spend or a fix| D[Steps: add, change, delete]
    D --> E[Prism: was each value really said?]
    E --> F[Cards. You confirm]
    C -->|a question| G[A plan: what, which days, how to show it]
    G --> H[Prism: is the plan right, and which things fit?]
    H --> I[Code adds it up]
    I --> J[105B writes the answer]
    J --> K[Prism and code check the answer]
    K --> L[Answer, chart and sources]
    C -->|a general fact| M[WHO or web pages]
    M --> K
```

If a check fails, the model hears exactly what was wrong and tries again, a few times at most. If no answer gets through, code writes a plain sentence with the numbers, or the app asks.

### Rules in the code

- **No made-up numbers.** Code puts the amounts in, and refuses an answer with a number that no step gave.
- **You confirm every change.** No amount in your words means no amount in the app.
- **Nutrition never comes from the model's memory.** It comes from USDA FoodData Central. For food that USDA does not have, it comes from web pages: and at least two sites must agree. These are shown as approximations, with links.
- **"Bought", never "ate".** Families share food.
- **No medical advice.**
- **Your list stays in your browser.** The server reads it to answer and does not store it. A test log exists only if a developer makes the folder `logs/requests`.

## Run it

You need Python 3.13, Node.js and a Sarvam API key.

```bash
git clone https://github.com/ullas-shivakumar-git/Karchu-Vechha.git
cd Karchu-Vechha

python -m venv .venv
.venv\Scripts\activate          # on Mac or Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # on Mac or Linux: cp .env.example .env
```

Put your key in `.env`, then start the server:

```bash
fastapi dev app/main.py
```

In a second terminal, start the page:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 and allow the microphone.

## Test it

The offline tests use a fake Sarvam, so they are free and need no key:

```bash
python -m evaluation.test_planner
```

The scripts named `live_*` in `evaluation/` make real calls and use credits.

## The code

```
app/
  routes/      what the page calls: listen, speak, nutrition, summary
  planner/     the steps for each message. Start with flow.py
  harness/     finds foods at USDA, and checks answers
  services/    Sarvam, USDA, WHO and web search
  prompts/     what the models are told
frontend/      the page, in React
evaluation/    offline tests, question sets and a made-up list of spends
```

## What is not perfect yet

This was built in a few days. It works, but it still makes mistakes.

**How often is it right?** I spoke 72 messages to the newest version, many of them tricky, and graded every answer by hand:

| Result | Messages |
|---|---|
| Right | 33 |
| Partly right | 15 |
| Wrong | 13 |
| The words made no sense, and it handled that well | 7 |
| The words made no sense, and it did not handle that well | 4 |

So of the 61 messages that made sense, 33 (54%) were fully right and 15 (25%) partly right. When it got stuck, I asked again, and each try counts. Some messages were not about spending at all, such as asking for Python code.

**What goes wrong**

- **The sum can be right for the wrong question.** Code does the adding, but the model decides what to add. Asked in Hindi about food ("खाने पर"), it may count only eating out. Open "What I counted" to check.
- **The checks can miss a wrong sentence.** Code refuses a number that no step worked out. But a real number can still be used wrongly. Once it said that monthly food spending went up to ₹7,068, when the highest month was ₹7,265.
- **Trends and comparisons are weak.** It called spending "increasing" when the first month had only 3 days of data.
- **It can ask the same thing again,** even after you reply "yes" or "both".
- **One message, one job.** If you change a price and ask a question in the same message, it can miss the change.

**Nutrition is approximate**

- Food without a known weight is left out. In the made-up test list, that was 57 of 261 food purchases.
- USDA is a US database, so Indian dishes are often missing. Then the app uses web pages.
- It shows what the money bought, not what a person ate. It is not medical advice.

**Speed, cost and privacy**

- A typical answer takes about 3 seconds, and 9 out of 10 came within 8 seconds on the last day of testing. A nutrition question can take more than 20 seconds.
- There is no spending limit on the Sarvam key yet, so do not put this online with your own key without adding one.
- Your list is saved only in your browser. But to answer, your voice and the spends it needs go to the server and to Sarvam, and food names go to USDA and web search.

## Author

[ullas-shivakumar-git](https://github.com/ullas-shivakumar-git)
