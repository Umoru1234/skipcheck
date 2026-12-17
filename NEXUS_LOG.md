# NEXUS_LOG

## 2026-12-15
- Built the Gemini meaning check: fixed instruction, JSON answers, key from .env, cached replies; 27 tests pass, no Gemini calls.
- Fixed: Gemini keyed readings by "en"/"fr" instead of full names; parser now accepts short codes (7d6588a).
- Failed: Google 503 "high demand"; crash replaced with one plain sentence, then switched model to gemini-3.5-flash and retried until all 8 answers were cached.
- Results: MEANING CHANGED for all_children_online, head_working, owns_bicycle; NEEDS A PERSON for cash_support; SAME MEANING for extra_support, has_electricity, owns_radio.
- False alarm: missed_meal flagged MEANING CHANGED, but the answer key allows SAME MEANING or NEEDS A PERSON; model error, not a planted problem.
- Day-one reader test passed on Monday (2026-12-14).

## 2026-12-16
- Review: added --redo QUESTION to review_questions.py; recorded the hand-checked missed_meal decision (SAME MEANING, "AI false alarm, checked by hand").
- Built the household simulation (skipcheck/simulation.py, simulate_households.py) from confirmed decisions, not raw AI verdicts: all_children_online and head_working lose follow-ups; cash_support needs a person; owns_bicycle: meaning changed, nobody skipped.
- Built the Yes/No label check (skipcheck/label_check.py, no AI): French "Non" stored as yes makes a household with no electricity skip light_source; unknown languages/labels get "can't tell".
- Bug the new tests caught: the follow-up helper assumed every language had a code and crashed on an unknown language (Vietnamese); fixed to use only resolved languages.
- Note: the "Problems where a household skips a follow-up" total does not count label problems yet.
- Built the Streamlit web page (app.py): upload, meaning check with progress, review buttons, plain-word results; reuses the package modules, no copies; README start instructions; household wording rewritten from the question text.
- Page fixes: uploaded forms find the terminal's review file by content or file name (unknown uploads go to reviews/); "1 problem found" singular; total counts only wrong follow-ups (label problems included), nobody-skipped and needs-a-person listed separately.
- Result on the sample form: 3 problems (all_children_online, head_working, has_electricity label flip), matching the answer key.
- Page additions: tick box per controlling question with a "Select all" box (check runs only on ticked ones; button greys out when none ticked); "Show all questions" toggle above the review (default off, pending questions stay open); results count only checked questions and name how many were skipped.
- Wrong count caught in my own new test: expected 8 findings on the tiny test form, really 6 (two questions are SAME MEANING); fixed before the run.
- Tested the page on a second, unseen form (English and Spanish, small farm survey): results matched the hidden answer key exactly — 2 meaning flips, 1 Yes/No label problem, 1 meaning changed with nobody skipped, 1 needs a person. The form is not in the project.
- First meaning check on a new form took about 2 minutes for 8 questions.
- Page improvements: meaning check asks up to 3 questions at once and waits/retries on 429; "Agree with all" button; unreviewed-count line under the total; flip sentences use the AI's own example household.
- Bug found by hand and fixed: pressing "Agree with all" crashed with NameError (review was loaded after the button); now loaded first, and a Streamlit AppTest runs the page, presses the button, and checks every pending question is agreed.
- Found by hand: a time-frame flip was missed; fixed. The meaning check now also returns the example household's answers per language; when the usual simulation finds no difference, those answers run through the real skip rules and count as a problem. Old cache entries keep working — only a question that needs example answers is asked again. Untestable changes now say "The meaning changed in a way SkipCheck can't test automatically yet. Please check this one by hand."
- Tests: 92 pass, no Gemini calls.

## 2026-12-17
- Found by hand: a dropped Gemini connection crashed Results; fixed. Gemini calls now retry 3 times with a short wait on dropped connections and timeouts (not only 429). Missing example-household answers are asked again when "Run meaning check" is pressed, with the progress bar, not while Results is drawing. If Gemini still can't be reached, the question is shown as untestable ("The meaning changed in a way SkipCheck can't test automatically yet. Please check this one by hand.") with a small line that Gemini couldn't be reached and pressing Run meaning check again may fix it.
- Tests: 99 pass, no Gemini calls (fake client that drops the connection, sample form and a made-up time-frame form).
- Found by hand: a Gemini call hung with no time limit; fixed. Every Gemini call now has a 30-second limit (enforced both in our code and handed to the google-genai library); a timeout counts as a dropped connection, so it retries 3 times and then shows the check-by-hand message instead of hanging or crashing.
- Tests: 103 pass, no Gemini calls (added a fake client that never answers).
- Found by hand: Results named tested questions as untested; fixed. The "Gemini couldn't be reached…" line now lists only questions that really ended as "check by hand" (not ones still tested from their readings). A question already counted as a problem (e.g. a Yes/No label problem like took_loan) is no longer also listed in Other notes as check-by-hand. After "Run meaning check" finishes, one line under the button says "Checked N questions in X seconds (A asked Gemini, B from saved answers)." and stays on the page until the next run.
- Tests: 107 pass, no Gemini calls.
- Found by hand: free tier allows 20 Gemini requests a day; now one request per form. One tiny terminal call gave 429 RESOURCE_EXHAUSTED: "Generate content requests per day limit exceeded on Free Tier", limit 20, model gemini-3.6-flash (our setting gemini-3.5-flash is mapped to it), reset in about 21 hours; the key and network were fine. The meaning check now sends all questions that need Gemini in one batch request (split at 10 questions), each question's piece saved on its own in gemini_cache.json under the same key, so old saved answers keep working and only new or edited questions (plus old answers missing example answers) are sent. A question missing or broken in the reply becomes "check by hand" only, is not saved, and costs no extra call. The run line now also gives the Gemini request count. A "per day" quota 429 fails at once with the reset time instead of waiting and retrying.
- Tests: 113 pass, no Gemini calls (fake Gemini client only; sample form and made-up forms).
- Polished the page for the demo (look only, no check changed): title with one plain sentence; sections numbered 1 Upload, 2 Run meaning check, 3 Review the AI's verdicts, 4 Results; review cards show a coloured verdict badge (red Meaning changed, green Same meaning, amber Needs a person) and "quoted words" moved into a closed "Show evidence" expander; Results shows the problem count large and each problem as a short card (bold question name, follow-up lost, asked in / skipped in chips). Colours live in skipcheck/page_style.py with light and dark palettes (follows Streamlit's theme, or the screen setting when unknown).
- Tests: 121 pass, no Gemini calls (page tests use only samples/sample_household.xlsx with saved answers).
