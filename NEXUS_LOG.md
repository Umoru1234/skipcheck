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
- Tests: 58 pass, no Gemini calls.
