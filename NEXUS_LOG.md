# NEXUS_LOG

## 2026-12-15
- Built the Gemini meaning check: fixed instruction, JSON answers, key from .env, cached replies.
- Tests: 26 pass using saved example answers, no Gemini calls.
- Failed: Google returned 503 "high demand" on live runs; fixed by replacing the crash with one plain sentence, cache untouched, retry free.
- Day-one reader test passed on Monday (2026-12-14).
