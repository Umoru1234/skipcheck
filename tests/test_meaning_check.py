"""Tests for skipcheck.meaning_check.

These tests only use saved example answers; they never call Gemini.
"""

import json
import re
import threading
import time
from pathlib import Path

import pytest

from skipcheck.form_reader import Question
from skipcheck.meaning_check import (
    BUSY_MESSAGE,
    GEMINI_MODEL,
    INSTRUCTION,
    LEGACY_JSON_SHAPE,
    GeminiClient,
    GeminiUnavailable,
    MeaningChecker,
    build_prompt,
    cache_key,
    parse_answer,
)

EXAMPLES = Path(__file__).parent / "example_answers"
LANGUAGES = ["English (en)", "French (fr)"]


def example(name) -> str:
    return (EXAMPLES / f"{name}.json").read_text(encoding="utf-8")


def make_question(name="all_children_online", labels=None):
    labels = labels or {
        "English (en)": "Can every child in your household get online at home?",
        "French (fr)": "Au moins un enfant de votre ménage peut-il accéder à Internet ?",
    }
    return Question(name, "select_one yes_no", labels, "", 0, "yes_no")


class FakeClient:
    """Stands in for Gemini; counts requests and keeps the prompts sent."""

    def __init__(self, reply):
        self.reply = reply
        self.calls = 0
        self.prompts = []

    def ask(self, prompt):
        self.calls += 1
        self.prompts.append(prompt)
        return self.reply(prompt) if callable(self.reply) else self.reply


def prompt_question_names(prompt):
    return re.findall(r"^Question name: (.+)$", prompt, flags=re.M)


def batch_reply_for(prompt, example_answers=None, verdict="SAME MEANING"):
    """A batch reply with one valid entry per question named in the prompt."""
    answers = {}
    for name in prompt_question_names(prompt):
        data = json.loads(example("missed_meal"))
        data["verdict"] = verdict
        if verdict == "MEANING CHANGED":
            data["example_household"] = "A household that missed a meal."
        if example_answers is not None:
            data["example_answers"] = example_answers
        answers[name] = data
    return json.dumps({"answers": answers})


def fake_client_factory(shared):
    """Returns a factory whose every client shares one reply and one count."""

    def factory(model):
        if "client" not in shared:
            shared["client"] = FakeClient(shared["reply"])
        return shared["client"]

    return factory


# --- parsing saved example answers --------------------------------------------

@pytest.mark.parametrize(
    "name, verdict",
    [
        ("all_children_online", "MEANING CHANGED"),
        ("missed_meal", "SAME MEANING"),
        ("cash_support", "NEEDS A PERSON TO DECIDE"),
        ("owns_bicycle", "MEANING CHANGED"),
    ],
)
def test_saved_example_answers_parse(name, verdict):
    parsed = parse_answer(example(name), LANGUAGES)
    assert parsed is not None
    assert parsed["verdict"] == verdict
    for language in LANGUAGES:
        assert language in parsed["readings"]


def test_short_language_codes_are_accepted():
    reply = json.loads(example("all_children_online"))
    reply["readings"] = {
        "en": reply["readings"]["English (en)"],
        "fr": reply["readings"]["French (fr)"],
    }
    parsed = parse_answer(json.dumps(reply), LANGUAGES)
    assert parsed is not None
    assert parsed["verdict"] == "MEANING CHANGED"


def test_reading_fields_are_present():
    parsed = parse_answer(example("missed_meal"), LANGUAGES)
    reading = parsed["readings"]["English (en)"]
    for field in ("who", "what", "quantity", "polarity", "time_frame"):
        assert field in reading
    assert isinstance(reading["deciding_words"], dict)


# --- replies that must be refused ----------------------------------------------

def test_plain_text_is_refused():
    assert parse_answer("I would say the meanings match.", LANGUAGES) is None


def test_unknown_verdict_is_refused():
    reply = json.loads(example("missed_meal"))
    reply["verdict"] = "PROBABLY FINE"
    assert parse_answer(json.dumps(reply), LANGUAGES) is None


def test_missing_language_is_refused():
    reply = json.loads(example("missed_meal"))
    del reply["readings"]["French (fr)"]
    assert parse_answer(json.dumps(reply), LANGUAGES) is None


def test_unknown_quantity_is_refused():
    reply = json.loads(example("missed_meal"))
    reply["readings"]["English (en)"]["quantity"] = "some"
    assert parse_answer(json.dumps(reply), LANGUAGES) is None


def test_changed_meaning_without_example_household_is_refused():
    reply = json.loads(example("all_children_online"))
    reply["example_household"] = ""
    assert parse_answer(json.dumps(reply), LANGUAGES) is None


def test_code_fences_are_stripped():
    fenced = "```json\n" + example("missed_meal") + "\n```"
    assert parse_answer(fenced, LANGUAGES) is not None


# --- the prompt ----------------------------------------------------------------

def test_prompt_contains_instruction_labels_and_options():
    question = make_question()
    options = {
        "yes": {"English (en)": "Yes", "French (fr)": "Oui"},
        "no": {"English (en)": "No", "French (fr)": "Non"},
    }
    prompt = build_prompt(question, options)
    assert INSTRUCTION in prompt
    assert question.name in prompt
    for label in question.labels.values():
        assert label in prompt
    assert "yes = Yes" in prompt and "yes = Oui" in prompt


# --- the cache -----------------------------------------------------------------

def test_second_run_answers_from_cache_without_new_calls(tmp_path):
    shared = {"reply": example("all_children_online")}
    cache_file = tmp_path / "cache.json"

    first = MeaningChecker(cache_file, make_client=fake_client_factory(shared))
    answer = first.check(make_question(), {})
    assert answer.verdict == "MEANING CHANGED"
    assert answer.from_cache is False
    assert shared["client"].calls == 1

    second = MeaningChecker(cache_file, make_client=fake_client_factory(shared))
    again = second.check(make_question(), {})
    assert again.verdict == "MEANING CHANGED"
    assert again.from_cache is True
    assert shared["client"].calls == 1  # no new call


def test_cache_key_changes_when_labels_change():
    options = {"yes": {"English (en)": "Yes"}}
    changed = make_question(
        labels={
            "English (en)": "Does every child get online at home?",
            "French (fr)": "Chaque enfant peut-il accéder à Internet ?",
        }
    )
    assert cache_key("model", make_question(), options) != cache_key(
        "model", changed, options
    )


def test_unreadable_reply_becomes_needs_a_person(tmp_path):
    shared = {"reply": "Sorry, I cannot help with that."}
    checker = MeaningChecker(
        tmp_path / "cache.json", make_client=fake_client_factory(shared)
    )
    answer = checker.check(make_question(), {})
    assert answer.verdict == "NEEDS A PERSON TO DECIDE"
    assert answer.readings == {}
    assert answer.note


# --- checking several questions at once ----------------------------------------

def _labels_for(number):
    return {
        "English (en)": f"Question number {number}?",
        "French (fr)": f"Question numéro {number} ?",
    }


def test_check_many_sends_all_questions_in_one_request_and_reuses_cache(tmp_path):
    shared = {"reply": lambda prompt: batch_reply_for(prompt)}
    cache_file = tmp_path / "cache.json"
    questions = [
        make_question(f"q{i}", labels=_labels_for(i)) for i in range(4)
    ]
    pairs = [(question, {}) for question in questions]

    seen = []
    checker = MeaningChecker(cache_file, make_client=fake_client_factory(shared))
    results = checker.check_many(pairs, on_result=lambda q, a: seen.append(q.name))
    assert set(results) == {question.name for question in questions}
    assert sorted(seen) == sorted(question.name for question in questions)
    assert shared["client"].calls == 1  # all four questions in one request
    assert checker.requests_made == 1
    prompt = shared["client"].prompts[0]
    for question in questions:
        assert f"Question name: {question.name}" in prompt
        assert results[question.name].verdict == "SAME MEANING"
        assert results[question.name].from_cache is False

    # each question is saved on its own, so only new or edited ones are sent
    cache = json.loads(cache_file.read_text(encoding="utf-8"))
    for question in questions:
        assert cache_key(GEMINI_MODEL, question, {}) in cache

    again = MeaningChecker(cache_file, make_client=fake_client_factory(shared)).check_many(pairs)
    assert all(answer.from_cache for answer in again.values())
    assert shared["client"].calls == 1  # no new request


def test_more_than_ten_questions_are_split_into_requests_of_at_most_ten(tmp_path):
    client = FakeClient(lambda prompt: batch_reply_for(prompt))
    questions = [
        make_question(f"q{i}", labels=_labels_for(i)) for i in range(12)
    ]
    checker = MeaningChecker(tmp_path / "cache.json", make_client=lambda model: client)
    results = checker.check_many([(question, {}) for question in questions])

    assert len(results) == 12
    assert client.calls == 2
    assert checker.requests_made == 2
    for prompt in client.prompts:
        assert 1 <= len(prompt_question_names(prompt)) <= 10


def test_saved_answers_are_never_re_asked_even_without_example_answers(tmp_path):
    """Old saved answers (including MEANING CHANGED ones without the example
    household's answers) are used exactly as saved: no Gemini call at all."""
    cache_file = tmp_path / "cache.json"
    changed = make_question("old_changed", labels=_labels_for(1))
    same = make_question("old_same", labels=_labels_for(2))
    legacy_changed = cache_key(GEMINI_MODEL, changed, {}, shape=LEGACY_JSON_SHAPE)
    legacy_same = cache_key(GEMINI_MODEL, same, {}, shape=LEGACY_JSON_SHAPE)
    cache_file.write_text(
        json.dumps(
            {
                legacy_changed: example("all_children_online"),
                legacy_same: example("missed_meal"),
            }
        ),
        encoding="utf-8",
    )

    def never(model):
        class NoClient:
            def ask(self, prompt):
                raise AssertionError("Gemini must not be called for saved answers")
        return NoClient()

    checker = MeaningChecker(cache_file, make_client=never)
    results = checker.check_many([(changed, {}), (same, {})])

    assert checker.requests_made == 0
    assert checker.failure is None
    assert checker.unreachable == []
    assert results["old_changed"].verdict == "MEANING CHANGED"
    assert results["old_changed"].from_cache is True
    assert results["old_changed"].example_answers == {}
    assert results["old_same"].verdict == "SAME MEANING"
    assert results["old_same"].from_cache is True


def test_only_new_questions_are_sent_when_old_saved_answers_exist(tmp_path):
    cache_file = tmp_path / "cache.json"
    old_question = make_question("old_changed", labels=_labels_for(1))
    new_question = make_question("brand_new", labels=_labels_for(2))
    legacy_key = cache_key(GEMINI_MODEL, old_question, {}, shape=LEGACY_JSON_SHAPE)
    cache_file.write_text(
        json.dumps({legacy_key: example("all_children_online")}), encoding="utf-8"
    )

    client = FakeClient(lambda prompt: batch_reply_for(prompt))
    checker = MeaningChecker(cache_file, make_client=lambda model: client)
    results = checker.check_many([(old_question, {}), (new_question, {})])

    assert client.calls == 1
    assert prompt_question_names(client.prompts[0]) == ["brand_new"]
    assert results["old_changed"].from_cache is True
    assert results["old_changed"].example_answers == {}
    assert results["brand_new"].from_cache is False


def test_missing_or_broken_question_in_reply_is_marked_check_by_hand(tmp_path):
    good = make_question("good_one", labels=_labels_for(1))
    missing = make_question("missing_one", labels=_labels_for(2))
    broken = make_question("broken_one", labels=_labels_for(3))

    def reply(prompt):
        return json.dumps(
            {
                "answers": {
                    "good_one": json.loads(example("missed_meal")),
                    "broken_one": {"verdict": "PROBABLY FINE"},
                }
            }
        )

    client = FakeClient(reply)
    cache_file = tmp_path / "cache.json"
    checker = MeaningChecker(cache_file, make_client=lambda model: client)
    results = checker.check_many([(good, {}), (missing, {}), (broken, {})])

    assert client.calls == 1  # no extra calls for the bad ones
    assert results["good_one"].verdict == "SAME MEANING"
    assert results["good_one"].from_cache is False
    for name in ("missing_one", "broken_one"):
        assert results[name].verdict == "NEEDS A PERSON TO DECIDE"
        assert results[name].readings == {}
        assert "missing or not a complete valid answer" in results[name].note

    # only the good one is saved; the bad ones are asked again next run
    cache = json.loads(cache_file.read_text(encoding="utf-8"))
    assert cache_key(GEMINI_MODEL, good, {}) in cache
    assert cache_key(GEMINI_MODEL, missing, {}) not in cache
    assert cache_key(GEMINI_MODEL, broken, {}) not in cache

    calls_before = client.calls
    again = MeaningChecker(cache_file, make_client=lambda model: client).check_many(
        [(good, {}), (missing, {}), (broken, {})]
    )
    assert client.calls == calls_before + 1  # one request for the two bad ones
    assert again["good_one"].from_cache is True


def test_a_failed_request_skips_the_rest_of_the_run(tmp_path):
    class DownClient:
        def __init__(self):
            self.calls = 0

        def ask(self, prompt):
            self.calls += 1
            raise GeminiUnavailable(
                "Gemini couldn't be reached: the connection dropped or timed out."
            )

    questions = [
        make_question(f"q{i}", labels=_labels_for(i)) for i in range(12)
    ]
    client = DownClient()
    checker = MeaningChecker(tmp_path / "cache.json", make_client=lambda model: client)
    results = checker.check_many([(question, {}) for question in questions])

    assert client.calls == 1  # one failed request; the rest of the run skips Gemini
    assert checker.requests_made == 1
    assert checker.failure
    assert set(checker.unreachable) == {question.name for question in questions}
    assert results == {}


# --- rate limits wait and retry ------------------------------------------------

def test_rate_limit_waits_and_retries_instead_of_failing(monkeypatch):
    from google import genai
    from google.genai.errors import ClientError

    calls = {"n": 0}

    class FakeModels:
        def generate_content(self, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise ClientError(
                    429, {"error": {"message": "Resource exhausted"}}, None
                )
            return type("Reply", (), {"text": "fine"})()

    class FakeGenai:
        models = FakeModels()

    monkeypatch.setattr(genai, "Client", lambda **kwargs: FakeGenai())
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    assert client.ask("hello", wait_seconds=0) == "fine"
    assert calls["n"] == 2


def test_daily_quota_429_fails_at_once_with_the_reset_time(monkeypatch):
    from google import genai
    from google.genai.errors import ClientError

    calls = {"n": 0}

    class FakeModels:
        def generate_content(self, **kwargs):
            calls["n"] += 1
            raise ClientError(
                429,
                {
                    "error": {
                        "message": (
                            "Quota exceeded for metric: generate_content_"
                            "free_tier_requests, limit: 20, model: gemini-3.6-flash, "
                            "description: Generate content requests per day limit "
                            "exceeded on Free Tier. Please retry in 20h58m37s. "
                            "'retryDelay': '75517s'"
                        )
                    }
                },
                None,
            )

    class FakeGenai:
        models = FakeModels()

    monkeypatch.setattr(genai, "Client", lambda **kwargs: FakeGenai())
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    started = time.monotonic()
    with pytest.raises(GeminiUnavailable) as caught:
        client.ask("hello", wait_seconds=0)
    assert time.monotonic() - started < 1  # no waiting and retrying
    assert calls["n"] == 1
    message = str(caught.value)
    assert "free daily limit is used up" in message
    assert "20 hours 58 minutes" in message


# --- dropped connections wait and retry ----------------------------------------

def _patch_genai(monkeypatch, generate_content):
    """Make GeminiClient talk to a fake endpoint that runs generate_content()."""
    from google import genai

    class FakeModels:
        def generate_content(self, **kwargs):
            return generate_content()

    class FakeGenai:
        models = FakeModels()

    monkeypatch.setattr(genai, "Client", lambda **kwargs: FakeGenai())


def test_dropped_connection_retries_only_once_and_then_succeeds(monkeypatch):
    import httpx2
    from skipcheck import meaning_check

    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx2.RemoteProtocolError(
                "Server disconnected without sending a response"
            )
        return type("Reply", (), {"text": "fine"})()

    _patch_genai(monkeypatch, generate)
    slept = []
    monkeypatch.setattr(meaning_check.time, "sleep", lambda s: slept.append(s))
    seen = []
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    assert client.ask("hello", on_busy=lambda n, w: seen.append((n, w))) == "fine"
    assert calls["n"] == 2  # one retry only, to save requests
    assert slept == [5.0]
    assert seen == [(1, 5.0)]


def test_dropped_connection_gives_up_after_one_retry(monkeypatch):
    import httpx2
    from skipcheck import meaning_check

    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        raise httpx2.RemoteProtocolError(
            "Server disconnected without sending a response"
        )

    _patch_genai(monkeypatch, generate)
    slept = []
    monkeypatch.setattr(meaning_check.time, "sleep", lambda s: slept.append(s))
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    with pytest.raises(GeminiUnavailable) as caught:
        client.ask("hello")
    assert calls["n"] == 2  # one try plus one retry
    assert slept == [5.0]
    message = str(caught.value)
    assert "couldn't be reached" in message
    assert "press Run again" in message
    assert "same command" not in message


def test_timeout_also_retries_like_busy(monkeypatch):
    import httpx2
    from skipcheck import meaning_check

    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx2.ReadTimeout("timed out")
        return type("Reply", (), {"text": "fine"})()

    _patch_genai(monkeypatch, generate)
    slept = []
    monkeypatch.setattr(meaning_check.time, "sleep", lambda s: slept.append(s))
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    assert client.ask("hello") == "fine"
    assert calls["n"] == 2
    assert slept == [5.0]


def test_call_that_never_answers_times_out_retries_and_gives_up(monkeypatch):
    from skipcheck import meaning_check

    never = threading.Event()
    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        never.wait()  # the fake endpoint never answers

    _patch_genai(monkeypatch, generate)
    slept = []
    monkeypatch.setattr(meaning_check.time, "sleep", lambda s: slept.append(s))
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key", timeout_seconds=0.05)
    started = time.monotonic()
    with pytest.raises(GeminiUnavailable) as caught:
        client.ask("hello")
    elapsed = time.monotonic() - started
    never.set()  # let the stuck fake calls finish

    assert calls["n"] == 2  # one try plus one retry, each cut off at the time limit
    assert slept == [5.0]
    assert elapsed < 5  # it gave up instead of hanging
    assert "couldn't be reached" in str(caught.value)


def test_call_that_hangs_once_is_retried_and_then_answers(monkeypatch):
    from skipcheck import meaning_check

    never = threading.Event()
    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        if calls["n"] == 1:
            never.wait()
        return type("Reply", (), {"text": "fine"})()

    _patch_genai(monkeypatch, generate)
    slept = []
    monkeypatch.setattr(meaning_check.time, "sleep", lambda s: slept.append(s))
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key", timeout_seconds=0.05)
    assert client.ask("hello") == "fine"
    never.set()
    assert calls["n"] == 2
    assert slept == [5.0]


def test_client_hands_the_time_limit_to_the_library(monkeypatch):
    from google import genai

    seen = {}

    class FakeModels:
        def generate_content(self, **kwargs):
            return type("Reply", (), {"text": "fine"})()

    def fake_client(**kwargs):
        seen.update(kwargs)
        return type("FakeGenai", (), {"models": FakeModels()})()

    monkeypatch.setattr(genai, "Client", fake_client)
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    assert client.timeout_seconds == 90.0  # a slow real reply took about 43 seconds
    assert seen["http_options"] == {"timeout": 90000}


def test_unexpected_errors_are_not_swallowed(monkeypatch):
    def generate():
        raise ValueError("a bug in our own code")

    _patch_genai(monkeypatch, generate)
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    with pytest.raises(ValueError):
        client.ask("hello")


# --- the example household's answers -------------------------------------------

def test_example_answers_are_read_as_structured_data():
    reply = json.loads(example("all_children_online"))
    reply["example_answers"] = {"English (en)": "No", "fr": "yes"}
    parsed = parse_answer(json.dumps(reply), LANGUAGES)
    assert parsed["example_answers"] == {"English (en)": "no", "French (fr)": "yes"}


def test_example_answers_that_are_not_yes_or_no_are_dropped():
    reply = json.loads(example("missed_meal"))
    reply["example_answers"] = {"English (en)": "maybe", "fr": "perhaps"}
    parsed = parse_answer(json.dumps(reply), LANGUAGES)
    assert parsed["example_answers"] == {}
    assert parsed["verdict"] == "SAME MEANING"


def test_checker_carries_example_answers(tmp_path):
    reply = json.loads(example("all_children_online"))
    reply["example_answers"] = {"English (en)": "no", "French (fr)": "yes"}
    shared = {"reply": json.dumps(reply)}
    checker = MeaningChecker(
        tmp_path / "cache.json", make_client=fake_client_factory(shared)
    )
    answer = checker.check(make_question(), {})
    assert answer.example_answers == {"English (en)": "no", "French (fr)": "yes"}


def test_old_cache_entries_keep_working_and_reask_one_question_only(tmp_path):
    cache_file = tmp_path / "cache.json"
    question = make_question()
    legacy_key = cache_key(GEMINI_MODEL, question, {}, shape=LEGACY_JSON_SHAPE)
    cache_file.write_text(
        json.dumps({legacy_key: example("missed_meal")}), encoding="utf-8"
    )
    shared = {
        "reply": json.dumps(
            {
                **json.loads(example("missed_meal")),
                "example_answers": {"English (en)": "yes", "French (fr)": "yes"},
            }
        )
    }

    checker = MeaningChecker(cache_file, make_client=fake_client_factory(shared))
    old = checker.check(question, {})
    assert old.from_cache is True
    assert "client" not in shared  # the old entry was reused: no client made
    assert old.example_answers == {}  # but it has no example answers

    fresh = checker.check(question, {}, use_legacy=False)
    assert fresh.from_cache is False
    assert shared["client"].calls == 1  # asked again for this question only
    assert fresh.example_answers == {"English (en)": "yes", "French (fr)": "yes"}

    again = MeaningChecker(cache_file, make_client=fake_client_factory(shared)).check(
        question, {}
    )
    assert again.from_cache is True  # the fresh answer is now the saved one
    assert shared["client"].calls == 1


# --- 503 servers busy: wait and retry, then a calm message ---------------------

def _busy_error():
    from google.genai.errors import ClientError

    return ClientError(503, {"error": {"message": "The model is overloaded."}}, None)


def test_busy_503_retries_after_5_15_and_30_seconds_and_then_succeeds(monkeypatch):
    from skipcheck import meaning_check

    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        if calls["n"] <= 3:
            raise _busy_error()
        return type("Reply", (), {"text": "fine"})()

    _patch_genai(monkeypatch, generate)
    slept = []
    monkeypatch.setattr(meaning_check.time, "sleep", lambda seconds: slept.append(seconds))
    seen = []
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    assert client.ask("hello", on_busy=lambda n, wait: seen.append((n, wait))) == "fine"
    assert calls["n"] == 4  # one try plus three retries
    assert slept == [5.0, 15.0, 30.0]
    assert seen == [(1, 5.0), (2, 15.0), (3, 30.0)]


def test_busy_503_still_busy_gives_the_calm_message(monkeypatch):
    from skipcheck import meaning_check

    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        raise _busy_error()

    _patch_genai(monkeypatch, generate)
    slept = []
    monkeypatch.setattr(meaning_check.time, "sleep", lambda seconds: slept.append(seconds))
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    with pytest.raises(GeminiUnavailable) as caught:
        client.ask("hello")
    assert calls["n"] == 4  # one try plus three retries, then give up
    assert slept == [5.0, 15.0, 30.0]
    assert str(caught.value) == (
        "Gemini is busy right now. Your wording is kept. "
        "Press Run again in a few minutes."
    )
    assert "same command" not in str(caught.value)


# --- busy codes (500, 502, 503, 504) vs key/model codes -----------------------

def _code_error(code):
    from google.genai.errors import ClientError

    return ClientError(code, {"error": {"message": "Something went wrong."}}, None)


@pytest.mark.parametrize("code", [500, 502, 503, 504])
def test_busy_codes_retry_after_5_15_and_30_seconds_and_then_succeed(
    monkeypatch, code
):
    from skipcheck import meaning_check

    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        if calls["n"] <= 3:
            raise _code_error(code)
        return type("Reply", (), {"text": "fine"})()

    _patch_genai(monkeypatch, generate)
    slept = []
    monkeypatch.setattr(meaning_check.time, "sleep", lambda s: slept.append(s))
    seen = []
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    assert client.ask("hello", on_busy=lambda n, w: seen.append((n, w))) == "fine"
    assert calls["n"] == 4  # one try plus three retries
    assert slept == [5.0, 15.0, 30.0]
    assert seen == [(1, 5.0), (2, 15.0), (3, 30.0)]


@pytest.mark.parametrize("code", [500, 502, 503, 504])
def test_busy_codes_give_the_calm_busy_message_not_the_key_message(monkeypatch, code):
    from skipcheck import meaning_check

    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        raise _code_error(code)

    _patch_genai(monkeypatch, generate)
    slept = []
    monkeypatch.setattr(meaning_check.time, "sleep", lambda s: slept.append(s))
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    with pytest.raises(GeminiUnavailable) as caught:
        client.ask("hello")
    assert calls["n"] == 4
    assert slept == [5.0, 15.0, 30.0]
    assert str(caught.value) == BUSY_MESSAGE
    assert "key" not in str(caught.value).lower()
    assert "model" not in str(caught.value).lower()


@pytest.mark.parametrize("code", [400, 401, 403, 404])
def test_key_or_model_codes_say_check_the_key_and_do_not_retry(monkeypatch, code):
    from skipcheck import meaning_check

    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        raise _code_error(code)

    _patch_genai(monkeypatch, generate)
    slept = []
    monkeypatch.setattr(meaning_check.time, "sleep", lambda s: slept.append(s))
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    with pytest.raises(GeminiUnavailable) as caught:
        client.ask("hello")
    assert calls["n"] == 1
    assert slept == []
    message = str(caught.value)
    assert f"error {code}" in message
    assert "Check that the key" in message
    assert "GEMINI_MODEL" in message


def test_other_error_codes_do_not_blame_the_key(monkeypatch):
    from skipcheck import meaning_check

    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        raise _code_error(409)

    _patch_genai(monkeypatch, generate)
    monkeypatch.setattr(meaning_check.time, "sleep", lambda s: None)
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    with pytest.raises(GeminiUnavailable) as caught:
        client.ask("hello")
    assert calls["n"] == 1
    message = str(caught.value)
    assert "error 409" in message
    assert "Nothing was saved" in message
    assert "Check that the key" not in message


def test_check_many_retries_a_busy_gemini_and_reports_it(tmp_path, monkeypatch):
    from skipcheck import meaning_check

    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        if calls["n"] == 1:
            raise _code_error(504)
        return type("Reply", (), {"text": batch_reply_for(prompt_holder[0])})()

    prompt_holder = [""]

    def generate_with_prompt():
        return generate()

    _patch_genai(monkeypatch, generate_with_prompt)

    class CapturingClient(GeminiClient):
        def ask(self, prompt, **kwargs):
            prompt_holder[0] = prompt
            return super().ask(prompt, **kwargs)

    slept = []
    monkeypatch.setattr(meaning_check.time, "sleep", lambda s: slept.append(s))
    question = make_question()
    checker = MeaningChecker(
        tmp_path / "cache.json",
        make_client=lambda model: CapturingClient(GEMINI_MODEL, "not-a-real-key"),
    )
    notices = []
    results = checker.check_many(
        [(question, {})], on_busy=lambda n, w: notices.append((n, w))
    )
    assert calls["n"] == 2
    assert slept == [5.0]
    assert notices == [(1, 5.0)]
    assert results[question.name].verdict == "SAME MEANING"
    assert checker.failure is None


def test_check_many_that_stays_busy_gives_the_calm_message(tmp_path, monkeypatch):
    from skipcheck import meaning_check

    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        raise _code_error(500)

    _patch_genai(monkeypatch, generate)
    slept = []
    monkeypatch.setattr(meaning_check.time, "sleep", lambda s: slept.append(s))
    question = make_question()
    checker = MeaningChecker(
        tmp_path / "cache.json",
        make_client=lambda model: GeminiClient(GEMINI_MODEL, "not-a-real-key"),
    )
    notices = []
    results = checker.check_many(
        [(question, {})], on_busy=lambda n, w: notices.append((n, w))
    )
    assert calls["n"] == 4
    assert slept == [5.0, 15.0, 30.0]
    assert notices == [(1, 5.0), (2, 15.0), (3, 30.0)]
    assert checker.failure == BUSY_MESSAGE
    assert checker.unreachable == [question.name]
    assert results == {}


# --- the daily Gemini request counter ------------------------------------------

def test_request_counter_counts_and_resets_on_a_new_pacific_day(tmp_path):
    from skipcheck import meaning_check

    log = tmp_path / "requests.json"
    assert meaning_check.requests_left(log) == 20
    assert meaning_check.record_request(path=log) == 1
    assert meaning_check.record_request(2, path=log) == 3
    assert meaning_check.requests_left(log) == 17
    assert json.loads(log.read_text(encoding="utf-8"))["count"] == 3

    # yesterday's count does not carry over
    log.write_text(json.dumps({"date": "2000-01-01", "count": 19}), encoding="utf-8")
    assert meaning_check.requests_left(log) == 20
    assert meaning_check.record_request(path=log) == 1
    # a broken file is treated as zero, never a crash
    log.write_text("not json", encoding="utf-8")
    assert meaning_check.requests_left(log) == 20


def test_daily_limit_reached_sets_zero_left(tmp_path):
    from skipcheck import meaning_check

    log = tmp_path / "requests.json"
    meaning_check.record_request(4, path=log)
    meaning_check.set_daily_limit_reached(path=log)
    assert meaning_check.requests_left(log) == 0
    assert meaning_check.record_request(path=log) == 21  # count may pass 20
    assert meaning_check.requests_left(log) == 0  # but never below zero


def test_pacific_day_resets_at_midnight_pacific_which_is_9am_lagos():
    from datetime import datetime, timezone
    from skipcheck.meaning_check import _pacific_today

    # 07:30 UTC = 8:30 AM Lagos = 23:30 the day before in Pacific (PST, UTC-8)
    assert _pacific_today(datetime(2026, 12, 19, 7, 30, tzinfo=timezone.utc)) == "2026-12-18"
    # 08:30 UTC = 9:30 AM Lagos = 00:30 Pacific: the Gemini day has reset
    assert _pacific_today(datetime(2026, 12, 19, 8, 30, tzinfo=timezone.utc)) == "2026-12-19"


def test_every_real_request_is_counted_retries_included(tmp_path, monkeypatch):
    from skipcheck import meaning_check

    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        if calls["n"] <= 2:
            raise _code_error(503)
        return type("Reply", (), {"text": "fine"})()

    _patch_genai(monkeypatch, generate)
    monkeypatch.setattr(meaning_check.time, "sleep", lambda s: None)
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    assert client.ask("hello") == "fine"
    assert calls["n"] == 3
    log = json.loads(meaning_check.REQUEST_LOG.read_text(encoding="utf-8"))
    assert log["count"] == 3  # one try plus two retries
    assert meaning_check.requests_left() == 17


def test_daily_limit_error_sets_the_counter_to_zero_left(monkeypatch):
    from google.genai.errors import ClientError
    from skipcheck import meaning_check

    def generate():
        raise ClientError(
            429,
            {
                "error": {
                    "message": (
                        "Quota exceeded: Generate content requests per day limit "
                        "exceeded on Free Tier. Please retry in 20h58m37s."
                    )
                }
            },
            None,
        )

    _patch_genai(monkeypatch, generate)
    meaning_check.record_request(3)
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    with pytest.raises(GeminiUnavailable):
        client.ask("hello", wait_seconds=0)
    assert meaning_check.requests_left() == 0
