SkipCheck. Work in progress.

## Running the web page

1. Install the libraries once: `pip install -r requirements.txt`
2. Put your Gemini key in the `.env` file in this folder, on the line `GEMINI_API_KEY=`
3. Start the page: `python -m streamlit run app.py` — it opens in your browser at http://localhost:8501

Upload an XLSForm (.xlsx), press **Run meaning check**, review the AI's verdicts, and read the results at the bottom. Saved Gemini answers and your saved decisions are reused, so a second run of the same form costs nothing.

## Running the checks from a terminal

- `python print_table.py samples/sample_household.xlsx` — yes/no questions and the follow-ups they control
- `python check_meaning.py samples/sample_household.xlsx` — ask Gemini about each question
- `python review_questions.py samples/sample_household.xlsx` — review the verdicts (add `--redo missed_meal` to revisit one)
- `python simulate_households.py samples/sample_household.xlsx` — the full plain-word report

Run the tests with `python -m pytest`.
