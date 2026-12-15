# NEXUS_LOG

## 2026-12-15
- Built the Gemini meaning check: fixed instruction, JSON answers, key from .env, cached replies; 27 tests pass, no Gemini calls.
- Fixed: Gemini keyed readings by "en"/"fr" instead of full names; parser now accepts short codes (7d6588a).
- Failed: Google 503 "high demand"; crash replaced with one plain sentence, then switched model to gemini-3.5-flash and retried until all 8 answers were cached.
- Results: MEANING CHANGED for all_children_online, head_working, owns_bicycle; NEEDS A PERSON for cash_support; SAME MEANING for extra_support, has_electricity, owns_radio.
- False alarm: missed_meal flagged MEANING CHANGED, but the answer key allows SAME MEANING or NEEDS A PERSON; model error, not a planted problem.
- Day-one reader test passed on Monday (2026-12-14).
