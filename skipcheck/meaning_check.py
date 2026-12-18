"""Ask Gemini whether the translations of a yes/no question keep the same meaning.

Every question is sent the same fixed instruction, together with its labels
and answer options in every language on the form.  Answers are cached on
disk, so re-running the check on the same form makes no new calls.

The API key is read from a .env file next to the project root and is never
printed or logged.
"""

import hashlib
import json
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

# --- settings -----------------------------------------------------------------

# Which Gemini model to ask.  "gemini-3.5-flash" is the regular free-tier
# Flash model; "gemini-3.5-flash-lite" is its lighter sibling.  Change this
# line to switch.
GEMINI_MODEL = "gemini-3.5-flash"

VERDICTS = {"SAME MEANING", "MEANING CHANGED", "NEEDS A PERSON TO DECIDE"}
QUANTITIES = {"all", "any", "none", "unclear"}
POLARITIES = {"positive", "negative"}

# The fixed instruction, sent word for word with every question.
INSTRUCTION = (
    "For each language: who is asked about, what is asked about them, "
    "quantity (all / any / none / unclear), polarity (positive / negative), "
    "time frame, and the exact words that decide each. Then one verdict: "
    "SAME MEANING, MEANING CHANGED or NEEDS A PERSON TO DECIDE. "
    "If MEANING CHANGED, give one example household that would answer Yes in "
    "one language and No in the other. Do not guess: if a wording is ambiguous "
    "in any language, say NEEDS A PERSON TO DECIDE. Read every question as "
    "part of a household survey, so unless a label names another group, "
    '"anyone" means anyone in the household.'
)

# How the answer must be shaped so it can be read without guessing.
# "example_answers" says what the example household would answer in each
# language, so a meaning flip can be run through the form's skip rules.
JSON_SHAPE = """Answer as JSON only, in exactly this shape:
{
  "readings": {
    "<language name, exactly as written above>": {
      "who": "...",
      "what": "...",
      "quantity": "all" | "any" | "none" | "unclear",
      "polarity": "positive" | "negative",
      "time_frame": "...",
      "deciding_words": {"who": "...", "what": "...", "quantity": "...", "polarity": "...", "time_frame": "..."}
    }
  },
  "verdict": "SAME MEANING" | "MEANING CHANGED" | "NEEDS A PERSON TO DECIDE",
  "example_household": "one example household, or an empty string",
  "example_answers": {"<language name, exactly as written above>": "yes" | "no"}
}"""

# The same per-question answer, asked for as one reply covering a batch of
# questions (one Gemini request per form, instead of one per question).
BATCH_JSON_SHAPE = """Answer every question as JSON only, in exactly this shape:
{
  "answers": {
    "<question name, exactly as written above>": {
      "readings": {
        "<language name, exactly as written above>": {
          "who": "...",
          "what": "...",
          "quantity": "all" | "any" | "none" | "unclear",
          "polarity": "positive" | "negative",
          "time_frame": "...",
          "deciding_words": {"who": "...", "what": "...", "quantity": "...", "polarity": "...", "time_frame": "..."}
        }
      },
      "verdict": "SAME MEANING" | "MEANING CHANGED" | "NEEDS A PERSON TO DECIDE",
      "example_household": "one example household, or an empty string",
      "example_answers": {"<language name, exactly as written above>": "yes" | "no"}
    }
  }
}"""

# The shape answers were asked for before "example_answers" existed.  Cache
# entries saved with it are still read; only a question that actually needs
# example answers is asked again.
LEGACY_JSON_SHAPE = """Answer as JSON only, in exactly this shape:
{
  "readings": {
    "<language name, exactly as written above>": {
      "who": "...",
      "what": "...",
      "quantity": "all" | "any" | "none" | "unclear",
      "polarity": "positive" | "negative",
      "time_frame": "...",
      "deciding_words": {"who": "...", "what": "...", "quantity": "...", "polarity": "...", "time_frame": "..."}
    }
  },
  "verdict": "SAME MEANING" | "MEANING CHANGED" | "NEEDS A PERSON TO DECIDE",
  "example_household": "one example household, or an empty string"
}"""


# --- the answer, once read ----------------------------------------------------


@dataclass
class Answer:
    """What SkipCheck concluded about one question."""

    question: str
    verdict: str
    readings: dict  # language -> reading (only present when the reply parsed)
    example_household: str
    raw: str  # the model's reply, kept for the record
    from_cache: bool = False
    note: str = ""  # why readings are empty, when they are
    example_answers: dict = field(default_factory=dict)  # language -> "yes"/"no"


# --- prompt -------------------------------------------------------------------


def build_prompt(question, options) -> str:
    """The fixed instruction plus one question's labels and answer options.

    "options" maps each answer code to {language: label}.
    """
    lines = [INSTRUCTION, "", JSON_SHAPE, "", f"Question name: {question.name}"]
    for language, label in question.labels.items():
        lines.append(f"{language} label: {label}")
    if options:
        lines.append("Answer options:")
        for language in question.labels:
            pairs = ", ".join(
                f"{code} = {labels.get(language, '')}"
                for code, labels in options.items()
            )
            lines.append(f"  {language}: {pairs}")
    return "\n".join(lines)


def build_batch_prompt(items) -> str:
    """The fixed instruction plus every question in a batch.

    "items" is a list of (question, options).  Each question's piece of the
    reply is the same as the single-question reply, keyed by question name.
    """
    lines = [INSTRUCTION, "", BATCH_JSON_SHAPE, ""]
    for question, options in items:
        lines.append(f"Question name: {question.name}")
        for language, label in question.labels.items():
            lines.append(f"{language} label: {label}")
        if options:
            lines.append("Answer options:")
            for language in question.labels:
                pairs = ", ".join(
                    f"{code} = {labels.get(language, '')}"
                    for code, labels in options.items()
                )
                lines.append(f"  {language}: {pairs}")
        lines.append("")
    return "\n".join(lines)


def cache_key(model: str, question, options, shape=None) -> str:
    """A fingerprint of everything that decides the answer to a question."""
    payload = json.dumps(
        {
            "model": model,
            "instruction": INSTRUCTION,
            "shape": JSON_SHAPE if shape is None else shape,
            "question": question.name,
            "labels": question.labels,
            "options": options,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# --- reading the reply --------------------------------------------------------


def _strip_code_fences(text: str) -> str:
    """Remove ```json fences if the model added them despite being told not to."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _language_code(language: str):
    """The short code inside a label column name: "English (en)" -> "en"."""
    match = re.search(r"\(([^()]+)\)\s*$", language)
    return match.group(1).strip().lower() if match else None


def _reading_for(readings: dict, language: str):
    """Find one language's reading, accepting its short code (e.g. "en")."""
    if language in readings:
        return readings[language]
    by_lower = {str(key).strip().lower(): value for key, value in readings.items()}
    if language.lower() in by_lower:
        return by_lower[language.lower()]
    code = _language_code(language)
    if code and code in by_lower:
        return by_lower[code]
    return None


def parse_answer(text: str, languages):
    """Return the reply as a dict, or None if it is not a complete valid answer.

    A reply only counts when it is JSON, names every language on the form,
    uses only the allowed quantities, polarities and verdicts, and gives an
    example household whenever the verdict is MEANING CHANGED.  Anything
    short of that returns None, and the caller reports NEEDS A PERSON TO
    DECIDE rather than filling in gaps itself.
    """
    try:
        data = json.loads(_strip_code_fences(text))
    except (json.JSONDecodeError, TypeError, AttributeError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("verdict") not in VERDICTS:
        return None
    if not isinstance(data.get("example_household", ""), str):
        return None
    if data["verdict"] == "MEANING CHANGED" and not data["example_household"].strip():
        return None
    readings = data.get("readings")
    if not isinstance(readings, dict):
        return None
    for language in languages:
        reading = _reading_for(readings, language)
        if not isinstance(reading, dict):
            return None
        if reading.get("quantity") not in QUANTITIES:
            return None
        if reading.get("polarity") not in POLARITIES:
            return None
        for field in ("who", "what", "time_frame"):
            if not isinstance(reading.get(field), str):
                return None
        words = reading.get("deciding_words")
        if not isinstance(words, dict):
            return None
        if not all(isinstance(value, str) for value in words.values()):
            return None

    # Example answers are optional: old saved replies do not have them, and a
    # value that is not yes/no is dropped rather than guessed at.
    example_answers = {}
    raw_answers = data.get("example_answers")
    if isinstance(raw_answers, dict):
        for language in languages:
            value = _reading_for(raw_answers, language)
            if isinstance(value, str) and value.strip().lower() in ("yes", "no"):
                example_answers[language] = value.strip().lower()
    data["example_answers"] = example_answers
    return data


def parse_batch_answer(text: str, items) -> dict:
    """Return {question name: parsed answer} for every question in "items"
    that has a complete valid answer in the batch reply.

    Missing or broken questions are left out, so only those questions are
    marked "check by hand"; the rest of the reply is still used.
    """
    try:
        data = json.loads(_strip_code_fences(text))
    except (json.JSONDecodeError, TypeError, AttributeError):
        return {}
    if not isinstance(data, dict):
        return {}
    answers = data.get("answers", data)
    if not isinstance(answers, dict):
        return {}
    found = {}
    for question, _options in items:
        entry = answers.get(question.name)
        if not isinstance(entry, dict):
            continue
        parsed = parse_answer(json.dumps(entry), question.labels.keys())
        if parsed is not None:
            found[question.name] = parsed
    return found


# --- cache --------------------------------------------------------------------


def load_cache(path) -> dict:
    path = Path(path)
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_cache(path, cache) -> None:
    Path(path).write_text(
        json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8"
    )


# --- the Gemini client --------------------------------------------------------


def load_api_key(env_path) -> str:
    """Read GEMINI_API_KEY from a .env file.  The key is never printed."""
    key = ""
    path = Path(env_path)
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("GEMINI_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
                break
    if not key:
        raise RuntimeError(
            "No GEMINI_API_KEY found. Open the .env file in the project folder "
            "in Notepad and paste your key after GEMINI_API_KEY="
        )
    return key


class GeminiUnavailable(RuntimeError):
    """Gemini could not answer; the message explains why in plain words."""


# Error class names that mean the connection dropped or timed out while
# talking to Gemini.  The HTTP library names may change between versions
# (for example httpx2.RemoteProtocolError), so they are matched by name.
_CONNECTION_ERROR_NAMES = {
    "RemoteProtocolError",
    "ProtocolError",
    "ConnectError",
    "ConnectTimeout",
    "ReadTimeout",
    "WriteTimeout",
    "PoolTimeout",
    "TimeoutException",
    "NetworkError",
    "ReadError",
    "WriteError",
    "CloseError",
    "ConnectionError",
    "TimeoutError",
}


def _is_connection_error(error) -> bool:
    """True when an error means the network dropped or timed out."""
    if isinstance(error, (ConnectionError, TimeoutError)):
        return True
    return any(cls.__name__ in _CONNECTION_ERROR_NAMES for cls in type(error).__mro__)


# How many questions go into one Gemini request.
BATCH_SIZE = 10

# No single Gemini call may wait longer than this.  A real request for one
# question was measured at about 43 seconds, so 90 gives Gemini room to
# answer instead of cutting a slow reply off as a timeout.
GEMINI_TIMEOUT_SECONDS = 90.0

# How long to wait before each retry when Gemini is busy.
BUSY_WAITS = (5.0, 15.0, 30.0)

# A timeout or dropped connection is retried only once, to save requests.
CONNECTION_WAITS = (5.0,)

# Error codes that mean Gemini is busy or overloaded (including timeouts
# and bad gateways): wait and retry, then say it is busy.
BUSY_CODES = {500, 502, 503, 504}

# Error codes that really do mean the key or model setting is wrong.
CONFIG_CODES = {400, 401, 403, 404}

BUSY_MESSAGE = (
    "Gemini is busy right now. Your wording is kept. "
    "Press Run again in a few minutes."
)

# --- the daily request counter --------------------------------------------------

# Gemini's free tier allows 20 requests a day; the day resets at midnight
# Pacific time (9 AM Lagos).  Every request the app sends is counted in a
# small local file that is not committed, so the page can warn before the
# limit is reached.  Google does not report the real number, so the count
# is only "about".
DAILY_REQUEST_LIMIT = 20
REQUEST_LOG = Path(__file__).resolve().parents[1] / "gemini_requests.json"
_PACIFIC = "America/Los_Angeles"


def _pacific_today(now=None) -> str:
    """Today's date in Pacific time (midnight Pacific is 9 AM in Lagos)."""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo

    now = now or datetime.now(timezone.utc)
    return now.astimezone(ZoneInfo(_PACIFIC)).date().isoformat()


def _log_path(path=None) -> Path:
    return Path(REQUEST_LOG if path is None else path)


def _read_log(path=None) -> dict:
    """Today's record {"date": ..., "count": ...}, reset on a new Pacific day."""
    path = _log_path(path)
    today = _pacific_today()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("date") == today:
            return {"date": today, "count": max(0, int(data.get("count", 0)))}
    except (OSError, ValueError, TypeError):
        pass
    return {"date": today, "count": 0}


def _write_log(record: dict, path=None) -> None:
    path = _log_path(path)
    try:
        path.write_text(json.dumps(record), encoding="utf-8")
    except OSError:
        pass  # a counter that cannot be saved must never break a check


def record_request(count: int = 1, path=None) -> int:
    """Count requests sent to Gemini today and return the new total."""
    record = _read_log(path)
    record["count"] += count
    _write_log(record, path)
    return record["count"]


def set_daily_limit_reached(path=None) -> int:
    """Gemini said the daily limit is used up: today has 0 requests left."""
    record = {"date": _pacific_today(), "count": DAILY_REQUEST_LIMIT}
    _write_log(record, path)
    return record["count"]


def requests_left(path=None) -> int:
    """About how many Gemini requests are left today (never below 0)."""
    return max(0, DAILY_REQUEST_LIMIT - _read_log(path)["count"])


def _daily_limit_message(error):
    """A plain message when a 429 means the free-tier daily limit is used
    up, else None.  Waiting a few seconds cannot help, so it fails at once."""
    text = str(error)
    lowered = text.lower()
    if "per day" not in lowered and "perday" not in lowered and "freetier" not in lowered:
        return None
    seconds = None
    match = re.search(r"retryDelay['\":\s]+(\d+)s", text)
    if match:
        seconds = int(match.group(1))
    else:
        match = re.search(r"retry in (?:(\d+)h)?(?:(\d+)m)?", text)
        if match and (match.group(1) or match.group(2)):
            seconds = int(match.group(1) or 0) * 3600 + int(match.group(2) or 0) * 60
    when = ""
    if seconds is not None:
        hours, minutes = divmod(max(1, seconds // 60), 60)
        parts = []
        if hours:
            parts.append(f"{hours} hours")
        if minutes:
            parts.append(f"{minutes} minutes")
        when = " It resets in about " + " ".join(parts) + "."
    return (
        "Gemini's free daily limit is used up (20 requests a day)."
        f"{when} Nothing was saved, so trying again after the reset costs "
        "nothing."
    )


def _call_with_time_limit(function, timeout_seconds):
    """Run function() and wait at most timeout_seconds for its answer.

    Raises TimeoutError when the call hangs, so a stuck request can never
    freeze the page.  The stuck worker is a daemon thread, so it cannot
    keep the program from exiting.
    """
    outcome = {}
    done = threading.Event()

    def run():
        try:
            outcome["value"] = function()
        except BaseException as error:  # passed back to the caller below
            outcome["error"] = error
        finally:
            done.set()

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    if not done.wait(timeout_seconds):
        raise TimeoutError(
            f"Gemini did not answer within {timeout_seconds:g} seconds"
        )
    if "error" in outcome:
        raise outcome["error"]
    return outcome["value"]


class GeminiClient:
    """A thin wrapper around one model on the google-genai library."""

    def __init__(
        self,
        model: str,
        api_key: str,
        timeout_seconds: float = GEMINI_TIMEOUT_SECONDS,
    ):
        from google import genai  # imported here so tests never need it

        self.timeout_seconds = timeout_seconds
        self._client = genai.Client(
            api_key=api_key,
            # the library also cancels its own request after the limit
            http_options={"timeout": int(timeout_seconds * 1000)},
        )
        self._model = model

    def ask(
        self,
        prompt: str,
        retries: int = 3,
        wait_seconds: float = 30.0,
        busy_waits=BUSY_WAITS,
        connection_waits=CONNECTION_WAITS,
        on_busy=None,
    ) -> str:
        from google.genai.errors import APIError

        attempts = 0
        busy_tries = 0
        connection_tries = 0
        while True:
            attempts += 1
            # Every request that really goes to Gemini is counted, retries too.
            record_request()
            try:
                response = _call_with_time_limit(
                    lambda: self._client.models.generate_content(
                        model=self._model,
                        contents=prompt,
                        config={"response_mime_type": "application/json"},
                    ),
                    self.timeout_seconds,
                )
                return response.text
            except APIError as error:
                code = getattr(error, "code", None)
                if code == 429:
                    daily = _daily_limit_message(error)
                    if daily is not None:
                        # The daily limit is used up: 0 requests left today.
                        set_daily_limit_reached()
                        raise GeminiUnavailable(daily) from error
                    if attempts < retries:
                        # Too many requests at once: wait and try again.
                        time.sleep(wait_seconds)
                        continue
                if code in BUSY_CODES:
                    # Servers busy, overloaded or timed out: wait and try
                    # again a few times before giving up.  "on_busy(try,
                    # wait)" lets a screen say so while it waits.
                    if busy_tries < len(busy_waits):
                        wait = busy_waits[busy_tries]
                        busy_tries += 1
                        if on_busy is not None:
                            on_busy(busy_tries, wait)
                        time.sleep(wait)
                        continue
                    raise GeminiUnavailable(BUSY_MESSAGE) from error
                if code in CONFIG_CODES:
                    raise GeminiUnavailable(
                        f"Gemini refused the request (error {code}). Check that the key "
                        "in .env is correct and that GEMINI_MODEL names a model you can use."
                    ) from error
                raise GeminiUnavailable(
                    f"Gemini refused the request (error {code}). Nothing was saved, "
                    "so trying again later costs nothing."
                ) from error
            except Exception as error:
                if not _is_connection_error(error):
                    raise
                # A dropped connection or a timeout is treated like Gemini
                # being busy, but retried only once to save requests.
                if connection_tries < len(connection_waits):
                    wait = connection_waits[connection_tries]
                    connection_tries += 1
                    if on_busy is not None:
                        on_busy(connection_tries, wait)
                    time.sleep(wait)
                    continue
                raise GeminiUnavailable(
                    "Gemini couldn't be reached: the connection dropped or timed out. "
                    "Nothing was saved for that question, so press Run again."
                ) from error


# --- the checker --------------------------------------------------------------


class MeaningChecker:
    """Checks questions, remembering every answer in a cache file."""

    def __init__(self, cache_path, model=GEMINI_MODEL, make_client=None):
        self.cache_path = Path(cache_path)
        self.model = model
        self.cache = load_cache(self.cache_path)
        # Tests pass their own client factory; production uses Gemini.
        self._make_client = make_client or self._default_client
        self._lock = threading.Lock()
        # Filled in by check_many for the screen: how many Gemini requests
        # were made, which questions Gemini could not be reached for, and
        # the plain error message when a request failed.
        self.requests_made = 0
        self.unreachable = []
        self.failure = None

    def _lookup(self, question, options, use_legacy: bool = True):
        """Find a saved answer: the current key first, then the old key."""
        key = cache_key(self.model, question, options)
        if key in self.cache:
            return self._answer_from(question, self.cache[key], from_cache=True), key
        if use_legacy:
            legacy_key = cache_key(
                self.model, question, options, shape=LEGACY_JSON_SHAPE
            )
            if legacy_key in self.cache:
                return self._answer_from(question, self.cache[legacy_key], from_cache=True), key
        return None, key

    def check(self, question, options, use_legacy: bool = True, on_busy=None) -> Answer:
        """One question's answer.  use_legacy=False asks Gemini again even if
        an older saved answer exists (used to get example answers).  "on_busy"
        is called while waiting to retry a busy Gemini (500, 502, 503, 504)."""
        answer, key = self._lookup(question, options, use_legacy)
        if answer is not None:
            return answer
        return self._check_one(question, options, key, on_busy)

    def check_many(self, pairs, on_result=None, on_ask=None, on_busy=None) -> dict:
        """Check several questions, sending Gemini as few requests as possible.

        "pairs" is a list of (question, options).  Saved answers are used
        exactly as saved and never re-asked, so a run with nothing new or
        edited makes no Gemini request at all.  New or edited questions go
        to Gemini together: one request per BATCH_SIZE questions.  Each
        question's piece of the reply is saved on its own, so a broken or
        missing question never spoils the others and is simply asked again
        next run.

        "on_result(question, answer)" is called each time an answer is ready.
        "on_ask(count, number, total)" is called before each Gemini request,
        so a screen can say what is happening while it waits.
        "on_busy(try, wait)" is called while waiting to retry a busy Gemini.
        """
        self.requests_made = 0
        self.unreachable = []
        self.failure = None
        results = {}
        todo = []
        for question, options in pairs:
            answer, key = self._lookup(question, options)
            if answer is not None:
                results[question.name] = answer
                if on_result is not None:
                    on_result(question, answer)
            else:
                todo.append((question, options, key))
        if not todo:
            return results

        chunks = [
            todo[start : start + BATCH_SIZE]
            for start in range(0, len(todo), BATCH_SIZE)
        ]
        for number, chunk in enumerate(chunks, 1):
            if self.failure is not None:
                # Gemini already failed this run: skip it for the rest.
                self.unreachable.extend(question.name for question, _, _ in chunk)
                continue
            if on_ask is not None:
                on_ask(len(chunk), number, len(chunks))
            self.requests_made += 1
            try:
                client = self._make_client(self.model)
                prompt = build_batch_prompt([(q, o) for q, o, _ in chunk])
                if on_busy is None:
                    raw = client.ask(prompt)
                else:
                    raw = client.ask(prompt, on_busy=on_busy)
            except RuntimeError as error:
                self.failure = str(error)
                self.unreachable.extend(question.name for question, _, _ in chunk)
                continue
            parsed = parse_batch_answer(raw, [(q, o) for q, o, _ in chunk])
            for question, _options, key in chunk:
                entry = parsed.get(question.name)
                if entry is None:
                    # Missing or broken in the reply: check this one by hand,
                    # and don't save it so a later run can ask again.
                    answer = Answer(
                        question.name,
                        "NEEDS A PERSON TO DECIDE",
                        {},
                        "",
                        "",
                        False,
                        "the model's reply for this question was missing or "
                        "not a complete valid answer",
                    )
                else:
                    raw_question = json.dumps(entry, ensure_ascii=False)
                    with self._lock:
                        self.cache[key] = raw_question
                        save_cache(self.cache_path, self.cache)
                    answer = self._answer_from(question, raw_question, from_cache=False)
                results[question.name] = answer
                if on_result is not None:
                    on_result(question, answer)
        return results

    def _check_one(self, question, options, key, on_busy=None) -> Answer:
        client = self._make_client(self.model)
        prompt = build_prompt(question, options)
        if on_busy is None:
            raw = client.ask(prompt)
        else:
            raw = client.ask(prompt, on_busy=on_busy)
        # Save at once: free-tier calls are limited and shouldn't be lost.
        with self._lock:
            self.cache[key] = raw
            save_cache(self.cache_path, self.cache)
        return self._answer_from(question, raw, from_cache=False)

    def _answer_from(self, question, raw, from_cache) -> Answer:
        parsed = parse_answer(raw, question.labels.keys())
        if parsed is None:
            return Answer(
                question.name,
                "NEEDS A PERSON TO DECIDE",
                {},
                "",
                raw,
                from_cache,
                "the model's reply was not a complete valid answer",
            )
        # Key the readings by the form's own language names, whatever the
        # model called them.
        readings = {}
        for language in question.labels:
            reading = _reading_for(parsed["readings"], language)
            if reading is not None:
                readings[language] = reading
        return Answer(
            question.name,
            parsed["verdict"],
            readings,
            parsed.get("example_household", ""),
            raw,
            from_cache,
            example_answers=parsed.get("example_answers", {}),
        )

    def _default_client(self, model):
        env_path = Path(__file__).resolve().parents[1] / ".env"
        return GeminiClient(model, load_api_key(env_path))
