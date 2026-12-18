# SkipCheck

SkipCheck checks a translated survey form for **yes/no questions whose translation sends households down the wrong path**.

It reads an XLSForm in any number of languages, asks Google's Gemini to read each language's version of every yes/no question (who is asked about, what is asked, how many, positive or negative, time frame, and the exact words that decide it), and then runs made-up example households through the form's real skip rules to see which households lose a follow-up question in one language but not another. It also checks whether the Yes/No answer labels sit on the wrong answer codes (for example, "Non" saved as `yes`).

A person always reviews the AI's verdicts before the household test runs: the AI can misread a translation, so you agree with each verdict or set it yourself.

## Who it is for

Survey teams using **ODK** or **KoboToolbox** who field multilingual forms and want to catch translation problems that change who gets asked what, before the survey goes into the field.

## What you need

- Python 3.10 or newer
- Your own **free Gemini API key** (from Google AI Studio). The free tier allows 20 requests a day; SkipCheck sends all questions of a run in one request (at most 10 per request) and reuses saved answers, so a form costs very little.
- The key goes in a file named `.env` in this folder, on one line:

  ```
  GEMINI_API_KEY=your-key-here
  ```

  `.env` is in `.gitignore` and must never be committed.

Only the question text is sent to Gemini (each question's name, its labels in every language, and its Yes/No answer labels). No answers or household data are sent. Use SkipCheck only on forms that are **not sensitive**.

## Install and run

```bash
pip install -r requirements.txt
python -m streamlit run app.py
```

The page opens in your browser at http://localhost:8501. Press **Try the sample form** to see it work with saved answers and no Gemini calls, or upload your own XLSForm (.xlsx):

1. **Load form** — upload the form or try the sample.
2. **Check meaning** — run the meaning check, look at the readings table and press **Confirm**.
3. **Run households** — see which example households are misrouted, language by language.
4. **Yes/No labels** — see whether the answer labels sit on the right codes.
5. **Fix the wording and run again** — type a corrected wording (or fix a swapped Yes/No label), press **Run again**, and see the households before and after, e.g. "Before: 1 household skipped. After: 0 skipped." The new wording is re-checked with one Gemini request (saved to the answer cache); your uploaded file is never changed and nothing is downloaded.

Near the top of the page, a small line shows about how many Gemini requests are left today, e.g. "Gemini requests left today: about 17 of 20". When 3 or fewer are left, a gentle warning appears before **Run meaning check** or **Run again**. The count is kept in a small local file (`gemini_requests.json`, not committed) and resets at midnight Pacific time (9 AM Lagos).

## Terminal tools

- `python print_table.py samples/sample_household.xlsx` — yes/no questions and the follow-ups they control
- `python check_meaning.py samples/sample_household.xlsx` — ask Gemini about each question
- `python review_questions.py samples/sample_household.xlsx` — review the verdicts
- `python simulate_households.py samples/sample_household.xlsx` — the full plain-word report
- `python -m pytest` — run the tests (no Gemini calls)

## Limits

Only yes/no questions are checked; text, number and multiple-choice questions are ignored. Skip rules are read from the `relevant` column only. Languages whose words for yes and no are not in SkipCheck's word list are reported as "can't tell" rather than guessed.

## How it was built

SkipCheck was built with **Claude Code** through **Fireworks Nexus** during the **Ultra-fast Buildathon**. The day-by-day log, including the bugs found by hand and how they were fixed, is in [NEXUS_LOG.md](NEXUS_LOG.md).
