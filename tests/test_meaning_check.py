"""Tests for skipcheck.meaning_check.

These tests only use saved example answers; they never call Gemini.
"""

import json
import threading
import time
from pathlib import Path

import pytest

from skipcheck.form_reader import Question
from skipcheck.meaning_check import (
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
    """Stands in for Gemini; counts how many times it was asked."""

    def __init__(self, reply):
        self.reply = reply
        self.calls = 0

    def ask(self, prompt):
        self.calls += 1
        return self.reply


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


def test_check_many_checks_each_question_once_and_reuses_cache(tmp_path):
    shared = {"reply": example("missed_meal")}
    cache_file = tmp_path / "cache.json"
    questions = [
        make_question(f"q{i}", labels=_labels_for(i)) for i in range(4)
    ]
    pairs = [(question, {}) for question in questions]

    seen = []
    results = MeaningChecker(
        cache_file, make_client=fake_client_factory(shared)
    ).check_many(pairs, on_result=lambda q, a: seen.append(q.name))
    assert set(results) == {question.name for question in questions}
    assert sorted(seen) == sorted(question.name for question in questions)
    assert shared["client"].calls == 4

    again = MeaningChecker(cache_file, make_client=fake_client_factory(shared)).check_many(pairs)
    assert all(answer.from_cache for answer in again.values())
    assert shared["client"].calls == 4  # no new calls


def test_check_many_never_exceeds_three_at_once(tmp_path):
    tracker = {"active": 0, "peak": 0}

    class SlowClient:
        def __init__(self, reply):
            self.reply = reply
            self.calls = 0

        def ask(self, prompt):
            self.calls += 1
            tracker["active"] += 1
            tracker["peak"] = max(tracker["peak"], tracker["active"])
            time.sleep(0.05)
            tracker["active"] -= 1
            return self.reply

    client = SlowClient(example("missed_meal"))
    questions = [
        make_question(f"q{i}", labels=_labels_for(100 + i)) for i in range(5)
    ]
    results = MeaningChecker(
        tmp_path / "cache.json", make_client=lambda model: client
    ).check_many([(question, {}) for question in questions], max_workers=3)
    assert len(results) == 5
    assert tracker["peak"] <= 3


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


def test_dropped_connection_retries_and_then_succeeds(monkeypatch):
    import httpx2

    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        if calls["n"] < 3:
            raise httpx2.RemoteProtocolError(
                "Server disconnected without sending a response"
            )
        return type("Reply", (), {"text": "fine"})()

    _patch_genai(monkeypatch, generate)
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    assert client.ask("hello", connection_wait_seconds=0) == "fine"
    assert calls["n"] == 3


def test_dropped_connection_gives_up_with_plain_message_after_three_tries(
    monkeypatch,
):
    import httpx2

    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        raise httpx2.RemoteProtocolError(
            "Server disconnected without sending a response"
        )

    _patch_genai(monkeypatch, generate)
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    with pytest.raises(GeminiUnavailable) as caught:
        client.ask("hello", connection_wait_seconds=0)
    assert calls["n"] == 3
    assert "couldn't be reached" in str(caught.value)


def test_timeout_also_retries(monkeypatch):
    import httpx2

    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx2.ReadTimeout("timed out")
        return type("Reply", (), {"text": "fine"})()

    _patch_genai(monkeypatch, generate)
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    assert client.ask("hello", connection_wait_seconds=0) == "fine"
    assert calls["n"] == 2


def test_call_that_never_answers_times_out_retries_and_gives_up(monkeypatch):
    never = threading.Event()
    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        never.wait()  # the fake endpoint never answers

    _patch_genai(monkeypatch, generate)
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key", timeout_seconds=0.05)
    started = time.monotonic()
    with pytest.raises(GeminiUnavailable) as caught:
        client.ask("hello", connection_wait_seconds=0)
    elapsed = time.monotonic() - started
    never.set()  # let the stuck fake calls finish

    assert calls["n"] == 3  # three tries, each cut off at the time limit
    assert elapsed < 5  # it gave up instead of hanging
    assert "couldn't be reached" in str(caught.value)


def test_call_that_hangs_once_is_retried_and_then_answers(monkeypatch):
    never = threading.Event()
    calls = {"n": 0}

    def generate():
        calls["n"] += 1
        if calls["n"] == 1:
            never.wait()
        return type("Reply", (), {"text": "fine"})()

    _patch_genai(monkeypatch, generate)
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key", timeout_seconds=0.05)
    assert client.ask("hello", connection_wait_seconds=0) == "fine"
    never.set()
    assert calls["n"] == 2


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
    assert client.timeout_seconds == 30.0
    assert seen["http_options"] == {"timeout": 30000}


def test_unexpected_errors_are_not_swallowed(monkeypatch):
    def generate():
        raise ValueError("a bug in our own code")

    _patch_genai(monkeypatch, generate)
    client = GeminiClient(GEMINI_MODEL, "not-a-real-key")
    with pytest.raises(ValueError):
        client.ask("hello", connection_wait_seconds=0)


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
