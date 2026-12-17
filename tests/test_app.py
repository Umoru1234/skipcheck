"""Tests for the web page itself, run with Streamlit's headless test runner.

The page's state is seeded directly, so no upload and no Gemini are needed.
"""

import json
import re
import threading
import time
from pathlib import Path

from openpyxl import Workbook
from streamlit.testing.v1 import AppTest

from skipcheck.form_reader import read_form
from skipcheck.meaning_check import (
    GEMINI_MODEL,
    LEGACY_JSON_SHAPE,
    Answer,
    cache_key,
)
from skipcheck.review import ReviewFile, fingerprint
from skipcheck.simulation import UNTESTABLE_NOTE

APP = Path(__file__).resolve().parents[1] / "app.py"
SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "sample_household.xlsx"
EN, FR = "English (en)", "French (fr)"


def seeded_answers(form):
    """A plain SAME MEANING answer for every yes/no question on the form."""
    answers = {}
    for question in form.yes_no_questions:
        readings = {
            language: {
                "who": "someone",
                "what": "something",
                "quantity": "any",
                "polarity": "positive",
                "time_frame": "now",
                "deciding_words": {"who": "someone"},
            }
            for language in form.languages
        }
        answers[question.name] = Answer(
            question.name,
            "SAME MEANING",
            readings,
            "",
            raw="",
            from_cache=True,
            # seeded so the page never needs to ask Gemini for them
            example_answers={language: "yes" for language in form.languages},
        )
    return answers


def make_page(tmp_path, step=1):
    """The page with the sample form loaded and answers ready."""
    form = read_form(SAMPLE)
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.session_state["form"] = form
    at.session_state["review"] = ReviewFile(tmp_path / "sample_household.review.json")
    at.session_state["answers"] = seeded_answers(form)
    at.session_state["form_digest"] = "seeded by the test"
    at.session_state["step"] = step
    return at, form


def goto_step(at, step):
    """Jump straight to a step and redraw the page."""
    at.session_state["step"] = step
    at.run()


def test_agree_with_all_button_agrees_with_every_pending_question(tmp_path):
    at, form = make_page(tmp_path, step=3)
    at.run()
    assert not at.exception

    button = next(b for b in at.button if b.label == "Agree with all")
    button.click()
    at.run()

    assert not at.exception
    after = ReviewFile(tmp_path / "sample_household.review.json")
    for question in form.yes_no_questions:
        decision = after.get(question.name)
        assert decision is not None, question.name
        assert decision.agreed is True
        assert decision.verdict == "SAME MEANING"


def test_agree_with_all_never_touches_a_decision_already_made(tmp_path):
    at, form = make_page(tmp_path, step=3)
    review = at.session_state["review"]
    first = form.yes_no_questions[0]
    options = form.choice_lists[first.choice_list]
    review.decide(
        first.name,
        "MEANING CHANGED",
        "checked by hand",
        agreed=False,
        fingerprint_value=fingerprint(first.labels, options, "SAME MEANING"),
    )
    review.save()

    at.run()
    assert not at.exception

    button = next(b for b in at.button if b.label == "Agree with all")
    button.click()
    at.run()

    assert not at.exception
    after = ReviewFile(tmp_path / "sample_household.review.json")
    kept = after.get(first.name)
    assert kept.verdict == "MEANING CHANGED"
    assert kept.note == "checked by hand"
    assert kept.agreed is False
    # every other question was agreed with
    for question in form.yes_no_questions[1:]:
        assert after.get(question.name).agreed is True


def test_page_runs_clean_before_any_review(tmp_path):
    at, _form = make_page(tmp_path)
    at.run()
    assert not at.exception
    assert any(">SkipCheck<" in m.value for m in at.markdown)


# --- a dropped Gemini connection while pressing "Run meaning check" ------------

def make_timeframe_form(tmp_path):
    """A made-up form where only the time frame differs between languages."""
    form = tmp_path / "timeframe.xlsx"
    workbook = Workbook()
    survey = workbook.active
    survey.title = "survey"
    survey.append(["type", "name", f"label::{EN}", f"label::{FR}", "relevant"])
    survey.append(
        [
            "select_one yes_no",
            "sold_produce",
            "In the last 7 days, did your household sell any farm produce?",
            "Récemment, votre ménage a-t-il vendu des produits de la ferme ?",
            "",
        ]
    )
    survey.append(
        [
            "text",
            "sale_place",
            "Where did you sell it?",
            "Où l'avez-vous vendue ?",
            "${sold_produce} = 'yes'",
        ]
    )
    choices = workbook.create_sheet("choices")
    choices.append(["list_name", "name", f"label::{EN}", f"label::{FR}"])
    choices.append(["yes_no", "yes", "Yes", "Oui"])
    choices.append(["yes_no", "no", "No", "Non"])
    workbook.save(form)
    return read_form(form)


def make_mixed_form(tmp_path):
    """A made-up form with one question testable from its readings alone
    (every vs at least one) and one that needs the example household
    (time frame only)."""
    form = tmp_path / "mixed.xlsx"
    workbook = Workbook()
    survey = workbook.active
    survey.title = "survey"
    survey.append(["type", "name", f"label::{EN}", f"label::{FR}", "relevant"])
    rows = [
        (
            "select_one yes_no",
            "q_every",
            "Can every child in your household get online at home?",
            "Au moins un enfant de votre ménage peut-il accéder à Internet ?",
            "",
        ),
        (
            "text",
            "barrier",
            "What stops them?",
            "Qu'est-ce qui les en empêche ?",
            "${q_every} = 'no'",
        ),
        (
            "select_one yes_no",
            "q_recent",
            "In the last 7 days, did your household sell any farm produce?",
            "Récemment, votre ménage a-t-il vendu des produits de la ferme ?",
            "",
        ),
        (
            "text",
            "sale_place",
            "Where did you sell it?",
            "Où l'avez-vous vendue ?",
            "${q_recent} = 'yes'",
        ),
    ]
    for row in rows:
        survey.append(list(row))
    choices = workbook.create_sheet("choices")
    choices.append(["list_name", "name", f"label::{EN}", f"label::{FR}"])
    choices.append(["yes_no", "yes", "Yes", "Oui"])
    choices.append(["yes_no", "no", "No", "Non"])
    workbook.save(form)
    return read_form(form)


def reply_json(languages, verdict, example_answers=None):
    readings = {
        language: {
            "who": "your household",
            "what": "the thing",
            "quantity": "any",
            "polarity": "positive",
            "time_frame": "now",
            "deciding_words": {"who": "your household"},
        }
        for language in languages
    }
    data = {
        "readings": readings,
        "verdict": verdict,
        "example_household": (
            "A household that sold half its harvest two weeks ago."
            if verdict == "MEANING CHANGED"
            else ""
        ),
    }
    if example_answers is not None:
        data["example_answers"] = example_answers
    return json.dumps(data)


def batch_reply_for(
    prompt, verdict="SAME MEANING", example_answers=None, languages=(EN, FR),
    overrides=None,
):
    """A batch reply with one valid entry per question named in the prompt."""
    overrides = overrides or {}
    answers = {}
    for name in re.findall(r"^Question name: (.+)$", prompt, flags=re.M):
        if name in overrides:
            if overrides[name] is not None:  # None leaves it out of the reply
                answers[name] = overrides[name]
        else:
            answers[name] = json.loads(reply_json(languages, verdict, example_answers))
    return json.dumps({"answers": answers})


def seed_old_cache(cache_file, form, target, replies=None, omit=()):
    """Saved answers from before example answers existed.

    "target" (a name or a list of names) has MEANING CHANGED; every other
    question is SAME MEANING.  "replies" maps a question name to its own
    saved reply text.  Questions named in "omit" are left out of the cache,
    so they have to be asked of Gemini.
    """
    targets = {target} if isinstance(target, str) else set(target)
    replies = replies or {}
    entries = {}
    for question in form.yes_no_questions:
        if question.name in omit:
            continue
        options = form.choice_lists.get(question.choice_list, {})
        verdict = "MEANING CHANGED" if question.name in targets else "SAME MEANING"
        key = cache_key(GEMINI_MODEL, question, options, shape=LEGACY_JSON_SHAPE)
        entries[key] = replies.get(
            question.name, reply_json(form.languages, verdict)
        )
    cache_file.write_text(json.dumps(entries), encoding="utf-8")


class DisconnectingModels:
    """Stands in for Gemini's endpoint: every call drops the connection."""

    def __init__(self):
        self.calls = 0

    def generate_content(self, **kwargs):
        import httpx2

        self.calls += 1
        raise httpx2.RemoteProtocolError(
            "Server disconnected without sending a response"
        )


class HangingModels:
    """Stands in for Gemini's endpoint: never answers at all."""

    def __init__(self):
        self.calls = 0
        self.release = threading.Event()

    def generate_content(self, **kwargs):
        self.calls += 1
        self.release.wait()  # hangs until the test lets go


class ReplyingModels:
    """Stands in for Gemini's endpoint: returns one valid batch answer."""

    def __init__(self, reply):
        self.reply = reply
        self.calls = 0
        self.prompts = []

    def generate_content(self, **kwargs):
        self.calls += 1
        prompt = kwargs.get("contents", "")
        self.prompts.append(prompt)
        text = self.reply(prompt) if callable(self.reply) else self.reply
        return type("Reply", (), {"text": text})()


def patch_gemini(monkeypatch, models, cache_file, timeout_seconds=0.05):
    """Point the page's meaning checker at a fake Gemini and a temp cache."""
    from google import genai

    from skipcheck import meaning_check

    class FakeGenai:
        def __init__(self, **kwargs):
            self.models = models

    class NoWaitGemini(meaning_check.GeminiClient):
        def ask(self, prompt, retries=3, wait_seconds=0.0, connection_wait_seconds=0.0):
            return super().ask(
                prompt,
                retries=retries,
                wait_seconds=wait_seconds,
                connection_wait_seconds=connection_wait_seconds,
            )

    real_checker = meaning_check.MeaningChecker

    class TempCacheChecker(real_checker):
        def __init__(
            self,
            cache_path,
            model=meaning_check.GEMINI_MODEL,
            make_client=None,
        ):
            super().__init__(
                cache_file,
                model=model,
                make_client=make_client
                or (
                    lambda m: NoWaitGemini(
                        m, "not-a-real-key", timeout_seconds=timeout_seconds
                    )
                ),
            )

    monkeypatch.setattr(genai, "Client", lambda **kwargs: FakeGenai())
    monkeypatch.setattr(meaning_check, "load_api_key", lambda path: "not-a-real-key")
    monkeypatch.setattr(meaning_check, "MeaningChecker", TempCacheChecker)


def page_for(form, tmp_path, target, replies=None, omit=()):
    """The page with an old saved answer for every question, target changed."""
    cache_file = tmp_path / "cache.json"
    seed_old_cache(cache_file, form, target, replies, omit)
    targets = [target] if isinstance(target, str) else list(target)
    review = ReviewFile(tmp_path / "form.review.json")
    for name in targets:
        review.decide(name, "MEANING CHANGED", agreed=False, fingerprint_value="x")
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.session_state["form"] = form
    at.session_state["review"] = review
    at.session_state["answers"] = {}
    at.session_state["form_digest"] = "seeded by the test"
    at.session_state["step"] = 2
    return at, cache_file


def press_run_meaning_check(at):
    next(b for b in at.button if b.label == "Run meaning check").click()
    at.run()


def summary_cards(at):
    """The three summary cards at the top of Results: [(number, label), ...]."""
    for element in at.markdown:
        if 'class="sc-summary"' in element.value:
            numbers = re.findall(r'sc-summary-number">(\d+)<', element.value)
            labels = re.findall(r'sc-summary-label">([^<]+)<', element.value)
            return list(zip(numbers, labels))
    return []


def problem_count_text(at):
    """The problem count on the first summary card, as plain words."""
    cards = summary_cards(at)
    if not cards:
        return ""
    number, label = cards[0]
    return f"{number} {label}"


def page_text(at):
    return (
        [m.value for m in at.markdown]
        + [c.value for c in at.caption]
        + [s.value for s in at.subheader]
    )


def test_dropped_connection_never_crashes_results_on_sample_form(tmp_path, monkeypatch):
    form = read_form(SAMPLE)
    models = DisconnectingModels()
    at, cache_file = page_for(
        form, tmp_path, "all_children_online", omit={"all_children_online"}
    )
    patch_gemini(monkeypatch, models, cache_file)

    at.run()
    assert not at.exception
    press_run_meaning_check(at)
    goto_step(at, 4)  # Results

    assert not at.exception
    assert models.calls == 3  # three tries, then a plain message
    assert at.session_state["gemini_unreachable"] == ["all_children_online"]
    text = "\n".join(page_text(at))
    assert UNTESTABLE_NOTE in text
    assert "Gemini couldn't be reached" in text
    assert "Run meaning check again" in text
    # no saved answer existed for it, so it is left for a person
    assert "all_children_online" not in at.session_state["answers"]


def test_gemini_call_that_never_answers_times_out_instead_of_hanging(
    tmp_path, monkeypatch
):
    form = read_form(SAMPLE)
    models = HangingModels()
    at, cache_file = page_for(
        form, tmp_path, "all_children_online", omit={"all_children_online"}
    )
    patch_gemini(monkeypatch, models, cache_file, timeout_seconds=0.05)

    at.run()
    started = time.monotonic()
    press_run_meaning_check(at)
    elapsed = time.monotonic() - started
    models.release.set()  # let the stuck fake calls finish
    goto_step(at, 4)  # Results

    assert not at.exception
    assert elapsed < 10  # it gave up instead of hanging
    assert models.calls == 3  # three tries, each cut off at the time limit
    assert at.session_state["gemini_unreachable"] == ["all_children_online"]
    text = "\n".join(page_text(at))
    assert UNTESTABLE_NOTE in text
    assert "Gemini couldn't be reached" in text
    assert "Run meaning check again" in text


def test_reach_line_lists_only_questions_that_ended_check_by_hand(
    tmp_path, monkeypatch
):
    form = make_mixed_form(tmp_path)
    every_reply = json.loads(reply_json(form.languages, "MEANING CHANGED"))
    every_reply["readings"][EN]["quantity"] = "all"  # French stays "any"
    models = DisconnectingModels()
    at, cache_file = page_for(
        form, tmp_path, ["q_every", "q_recent"],
        replies={"q_every": json.dumps(every_reply)},
        omit={"q_recent"},
    )
    patch_gemini(monkeypatch, models, cache_file)

    at.run()
    press_run_meaning_check(at)
    goto_step(at, 4)  # Results

    assert not at.exception
    # Gemini could not be reached for q_recent (no saved answer)...
    assert at.session_state["gemini_unreachable"] == ["q_recent"]
    # ...while q_every came from a saved answer, was tested from its readings
    # and counted, so the reach line must not name it.
    text = "\n".join(page_text(at))
    assert problem_count_text(at) == "1 problem found"
    assert UNTESTABLE_NOTE in text
    reach = next(c.value for c in at.caption if "Gemini couldn't be reached" in c.value)
    assert "q_recent" in reach
    assert "q_every" not in reach


def test_question_counted_as_a_problem_is_not_also_shown_as_check_by_hand(tmp_path):
    at, form = make_page(tmp_path, step=4)
    answers = at.session_state["answers"]
    # Identical readings: the meaning simulation can find no household.
    answers["has_electricity"].verdict = "MEANING CHANGED"
    answers["has_electricity"].example_answers = {}
    at.session_state["review"].decide(
        "has_electricity", "MEANING CHANGED", agreed=False, fingerprint_value="x"
    )

    at.run()

    assert not at.exception
    text = "\n".join(page_text(at))
    assert problem_count_text(at) == "1 problem found"
    # has_electricity is shown once, as the Yes/No label problem about light_source
    assert "Yes/No labels on wrong codes" in text
    assert "light_source" in text
    assert UNTESTABLE_NOTE not in text


def test_run_line_counts_asked_and_saved_answers_and_stays_on_the_page(
    tmp_path, monkeypatch
):
    form = read_form(SAMPLE)
    models = ReplyingModels(
        lambda prompt: batch_reply_for(
            prompt, "MEANING CHANGED", {EN: "no", FR: "yes"}
        )
    )
    at, cache_file = page_for(form, tmp_path, "all_children_online")
    patch_gemini(monkeypatch, models, cache_file)

    at.run()
    assert "Checked" not in "\n".join(page_text(at))  # nothing run yet

    press_run_meaning_check(at)

    assert not at.exception
    assert models.calls == 0  # every answer was saved
    line = next(c.value for c in at.caption if c.value.startswith("Checked "))
    assert line == (
        "Checked 8 questions in "
        + line.split(" in ", 1)[1].split(" seconds", 1)[0]
        + " seconds (0 Gemini requests: 0 asked Gemini, 8 from saved answers)."
    )

    at.run()  # a later redraw keeps the line
    assert not at.exception
    assert any(c.value == line for c in at.caption)


def test_page_asks_gemini_for_all_new_questions_in_one_request(
    tmp_path, monkeypatch
):
    form = read_form(SAMPLE)
    models = ReplyingModels(lambda prompt: batch_reply_for(prompt, "SAME MEANING"))
    cache_file = tmp_path / "cache.json"
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.session_state["form"] = form
    at.session_state["review"] = ReviewFile(tmp_path / "form.review.json")
    at.session_state["answers"] = {}
    at.session_state["form_digest"] = "seeded by the test"
    at.session_state["step"] = 2
    patch_gemini(monkeypatch, models, cache_file)

    at.run()
    press_run_meaning_check(at)

    assert not at.exception
    assert models.calls == 1  # all 8 questions of the sample form in one request
    names = re.findall(r"^Question name: (.+)$", models.prompts[0], flags=re.M)
    assert len(names) == 8
    assert len(at.session_state["answers"]) == 8
    line = next(c.value for c in at.caption if c.value.startswith("Checked "))
    assert "(1 Gemini request: 8 asked Gemini, 0 from saved answers)" in line


def test_question_missing_from_batch_reply_is_the_only_one_checked_by_hand(
    tmp_path, monkeypatch
):
    form = make_mixed_form(tmp_path)
    every = json.loads(reply_json(form.languages, "MEANING CHANGED", {EN: "no", FR: "yes"}))
    every["readings"][EN]["quantity"] = "all"  # French stays "any"
    models = ReplyingModels(
        lambda prompt: batch_reply_for(
            prompt, overrides={"q_every": every, "q_recent": None}  # q_recent left out
        )
    )
    at, cache_file = page_for(
        form, tmp_path, ["q_every", "q_recent"], omit={"q_every", "q_recent"}
    )
    patch_gemini(monkeypatch, models, cache_file)

    at.run()
    press_run_meaning_check(at)
    goto_step(at, 4)  # Results

    assert not at.exception
    assert models.calls == 1  # no extra call for the missing question
    answers = at.session_state["answers"]
    assert answers["q_every"].verdict == "MEANING CHANGED"
    assert answers["q_recent"].verdict == "NEEDS A PERSON TO DECIDE"
    text = "\n".join(page_text(at))
    assert problem_count_text(at) == "1 problem found"  # q_every still tested
    assert f"q_recent: {UNTESTABLE_NOTE}" in text  # only q_recent by hand


def test_dropped_connection_on_made_up_form_never_crashes(
    tmp_path, monkeypatch
):
    """The only question had no saved answer and Gemini was down: the page
    shows the plain error and stays on the meaning check step."""
    form = make_timeframe_form(tmp_path)
    models = DisconnectingModels()
    at, cache_file = page_for(
        form, tmp_path, "sold_produce", omit={"sold_produce"}
    )
    patch_gemini(monkeypatch, models, cache_file)

    at.run()
    press_run_meaning_check(at)

    assert not at.exception
    assert models.calls == 3
    assert at.session_state["gemini_unreachable"] == ["sold_produce"]
    assert any("Gemini couldn't be reached" in e.value for e in at.error)
    goto_step(at, 4)  # step 4 is not ready: no answers yet
    assert [h.value for h in at.header] == ["2. Meaning check"]


def test_saved_answers_without_example_answers_make_no_gemini_call(tmp_path, monkeypatch):
    """Every question comes from saved answers: no Gemini request at all, and
    the MEANING CHANGED one without an example household is check by hand."""
    form = make_timeframe_form(tmp_path)
    models = DisconnectingModels()
    at, cache_file = page_for(form, tmp_path, "sold_produce")
    patch_gemini(monkeypatch, models, cache_file)

    at.run()
    assert not at.exception
    assert "4. Results" not in [h.value for h in at.header]  # nothing drawn yet

    press_run_meaning_check(at)

    assert not at.exception
    assert models.calls == 0  # no Gemini call: all answers were saved
    assert at.session_state["gemini_unreachable"] == []
    answer = at.session_state["answers"]["sold_produce"]
    assert answer.from_cache is True
    assert answer.example_answers == {}
    line = next(c.value for c in at.caption if c.value.startswith("Checked "))
    assert "(0 Gemini requests: 0 asked Gemini, 1 from saved answers)" in line

    goto_step(at, 4)  # Results
    text = "\n".join(page_text(at))
    assert UNTESTABLE_NOTE in text  # MEANING CHANGED without example answers
    assert "Gemini couldn't be reached" not in text


def test_saved_same_meaning_answers_without_example_are_never_check_by_hand(
    tmp_path, monkeypatch
):
    """SAME MEANING questions do not need an example household."""
    form = read_form(SAMPLE)
    cache_file = tmp_path / "cache.json"
    entries = {}
    for question in form.yes_no_questions:
        options = form.choice_lists.get(question.choice_list, {})
        key = cache_key(GEMINI_MODEL, question, options, shape=LEGACY_JSON_SHAPE)
        entries[key] = reply_json(form.languages, "SAME MEANING")
    cache_file.write_text(json.dumps(entries), encoding="utf-8")
    review = ReviewFile(tmp_path / "form.review.json")
    for question in form.yes_no_questions:
        review.decide(question.name, "SAME MEANING", agreed=True, fingerprint_value="x")
    models = DisconnectingModels()
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.session_state["form"] = form
    at.session_state["review"] = review
    at.session_state["answers"] = {}
    at.session_state["form_digest"] = "seeded by the test"
    at.session_state["step"] = 2
    patch_gemini(monkeypatch, models, cache_file)

    at.run()
    press_run_meaning_check(at)
    assert not at.exception
    assert models.calls == 0
    goto_step(at, 4)
    assert summary_cards(at) == [
        ("1", "problem found"),  # only the sample form's label problem
        ("0", "meaning changed, nobody skipped"),
        ("0", "check by hand"),
    ]
    assert UNTESTABLE_NOTE not in "\n".join(page_text(at))


# --- the finished look and step flow (sample form, saved answers only) ---------

def test_page_shows_hero_and_step_bar(tmp_path):
    at, _form = make_page(tmp_path)
    at.run()

    assert not at.exception
    hero = next(m.value for m in at.markdown if 'class="sc-hero"' in m.value)
    assert ">SkipCheck<" in hero
    assert "Catch translated yes/no questions that send households down the wrong path." in hero
    assert hero.count('class="sc-how-card"') == 3
    for title in ("Upload your form", "AI compares each language", "See who gets skipped"):
        assert title in hero
    # the step bar across the top names all four steps
    bar = next(m.value for m in at.markdown if 'class="sc-steps"' in m.value)
    for label in ("1 Upload", "2 Meaning check", "3 Review", "4 Results"):
        assert label in bar
    assert [h.value for h in at.header] == ["1. Upload"]  # one step at a time


def test_upload_step_is_a_drag_and_drop_card_with_sample_button(tmp_path):
    at, _form = make_page(tmp_path, step=1)
    at.run()

    assert not at.exception
    text = "\n".join(page_text(at))
    assert "Drop your XLSForm here" in text
    assert "Accepted file types: .xlsx" in text
    assert next(b for b in at.button if b.label == "Try the sample form")


def test_review_shows_verdict_badges_and_evidence_closed_by_default(tmp_path):
    at, _form = make_page(tmp_path, step=3)
    answers = at.session_state["answers"]
    answers["all_children_online"].verdict = "MEANING CHANGED"
    answers["missed_meal"].verdict = "NEEDS A PERSON TO DECIDE"

    at.run()

    assert not at.exception
    text = "\n".join(page_text(at))
    assert 'sc-badge-changed">Meaning changed<' in text
    assert 'sc-badge-same">Same meaning<' in text
    assert 'sc-badge-person">Needs a person<' in text
    evidence = [e for e in at.expander if e.label == "Show evidence"]
    assert len(evidence) == 8
    assert all(e.proto.expanded is False for e in evidence)
    # the quoted words live inside the closed "Show evidence" expanders
    assert any("quoted words:" in m.value for m in evidence[0].markdown)
    assert not any("quoted words" in c.value for c in at.caption)


def test_results_show_summary_and_coloured_problem_cards(tmp_path):
    at, _form = make_page(tmp_path, step=4)
    answers = at.session_state["answers"]
    target = answers["all_children_online"]
    target.verdict = "MEANING CHANGED"
    target.readings[EN]["quantity"] = "all"  # French stays "any"
    target.example_answers = {}
    at.session_state["review"].decide(
        "all_children_online", "MEANING CHANGED", agreed=False, fingerprint_value="x"
    )

    at.run()

    assert not at.exception
    # one meaning flip (all_children_online) plus the sample form's one
    # Yes/No label problem (has_electricity)
    assert problem_count_text(at) == "2 problems found"
    cards = [m.value for m in at.markdown if 'class="sc-card ' in m.value]
    card = next(c for c in cards if ">all_children_online<" in c)
    assert 'class="sc-card sc-card-flip"' in card  # red left edge
    assert "Loses follow-up: <b>online_barriers</b>" in card
    assert "Asked in: English (en)" in card
    assert "Skipped in: French (fr)" in card
    # the label problem gets the same card shape with an orange left edge
    label_card = next(c for c in cards if ">has_electricity<" in c)
    assert 'class="sc-card sc-card-label"' in label_card
    assert "Loses follow-up: <b>light_source</b>" in label_card
    assert "Asked in:" in label_card and "Skipped in:" in label_card


def test_page_style_covers_light_and_dark(tmp_path):
    at, _form = make_page(tmp_path)
    at.run()

    assert not at.exception
    style = next(m.value for m in at.markdown if m.value.startswith("<style>"))
    assert "prefers-color-scheme: dark" in style  # unknown theme follows the screen
    assert "fonts.googleapis.com/css2?family=Inter" in style  # one modern font
    assert "#ffffff" in style  # light page colour
    assert "#0b0f17" in style  # dark page colour
    assert "linear-gradient" in style  # soft gradient behind the hero


# --- step-by-step product: step bar, Back/Next, sample button, FAQ ------------

def test_step_bar_locks_steps_not_ready_with_short_reasons():
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.run()

    assert not at.exception
    bar = next(m.value for m in at.markdown if 'class="sc-steps"' in m.value)
    assert "sc-step-current" in bar
    assert "Upload a form first" in bar
    assert "Run the meaning check first" in bar
    assert "Review the verdicts first" in bar
    assert next(b for b in at.button if b.label == "Next").disabled
    assert next(b for b in at.button if b.label == "Back").disabled


def test_back_and_next_buttons_walk_through_the_steps_one_at_a_time(tmp_path):
    at, _form = make_page(tmp_path, step=1)
    at.run()

    assert not at.exception
    assert [h.value for h in at.header] == ["1. Upload"]
    assert next(b for b in at.button if b.label == "Back").disabled
    next_button = next(b for b in at.button if b.label == "Next")
    assert not next_button.disabled

    next_button.click()
    at.run()
    assert [h.value for h in at.header] == ["2. Meaning check"]

    next(b for b in at.button if b.label == "Next").click()
    at.run()
    assert [h.value for h in at.header] == ["3. Review"]
    # step 4 is greyed out until something is reviewed
    assert next(b for b in at.button if b.label == "Next").disabled
    bar = next(m.value for m in at.markdown if 'class="sc-steps"' in m.value)
    assert "Review the verdicts first" in bar

    next(b for b in at.button if b.label == "Back").click()
    at.run()
    assert [h.value for h in at.header] == ["2. Meaning check"]


def test_try_the_sample_form_loads_the_sample_and_uses_saved_answers(
    tmp_path, monkeypatch
):
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.run()
    next(b for b in at.button if b.label == "Try the sample form").click()
    at.run()

    assert not at.exception
    assert at.session_state["step"] == 2
    assert [h.value for h in at.header] == ["2. Meaning check"]
    form = at.session_state["form"]
    assert len(form.yes_no_questions) == 8

    # Saved answers only: a Gemini that would fail the test if it were called.
    class NeverCalledModels:
        def __init__(self):
            self.calls = 0

        def generate_content(self, **kwargs):
            self.calls += 1
            raise AssertionError("Gemini should not be called")

    models = NeverCalledModels()
    cache_file = tmp_path / "cache.json"
    entries = {}
    for question in form.yes_no_questions:
        options = form.choice_lists.get(question.choice_list, {})
        entries[cache_key(GEMINI_MODEL, question, options)] = reply_json(
            form.languages, "SAME MEANING"
        )
    cache_file.write_text(json.dumps(entries), encoding="utf-8")
    patch_gemini(monkeypatch, models, cache_file)

    press_run_meaning_check(at)

    assert not at.exception
    assert models.calls == 0
    assert len(at.session_state["answers"]) == 8


def test_faq_at_the_bottom_is_an_accordion_with_a_footer(tmp_path):
    at, _form = make_page(tmp_path)
    at.run()

    assert not at.exception
    assert not any(b.label == "FAQ" for b in at.button)  # no top button any more
    faq_questions = [
        "What does SkipCheck check?",
        "Which forms work?",
        "Does SkipCheck change my form?",
        "What is sent to Gemini?",
        "Why does a person review the AI's verdicts?",
        'What does "meaning changed, nobody skipped" mean?',
        'What does "check by hand" mean?',
        "What are the limits?",
    ]
    accordions = {e.label: e for e in at.expander}
    for question in faq_questions:
        assert question in accordions
        assert accordions[question].proto.expanded is False  # closed by default
    text = "\n".join(page_text(at))
    assert "ODK or KoboToolbox" in text
    assert "Only the question text" in text
    assert "Only yes/no questions are checked" in text
    footer = next(m.value for m in at.markdown if 'class="sc-footer"' in m.value)
    assert "never changed" in footer


def test_results_summary_cards_and_household_table(tmp_path):
    at, _form = make_page(tmp_path, step=4)
    answers = at.session_state["answers"]
    flip = answers["all_children_online"]
    flip.verdict = "MEANING CHANGED"
    flip.readings[EN]["quantity"] = "all"  # French stays "any"
    flip.example_answers = {}
    # no follow-up depends on owns_bicycle: meaning changed, nobody skipped
    answers["owns_bicycle"].verdict = "MEANING CHANGED"
    # missed_meal: same readings in both languages and no example answers,
    # so SkipCheck cannot build a household: check by hand
    answers["missed_meal"].verdict = "MEANING CHANGED"
    answers["missed_meal"].example_answers = {}
    for name in ("all_children_online", "owns_bicycle", "missed_meal"):
        at.session_state["review"].decide(
            name, "MEANING CHANGED", agreed=False, fingerprint_value="x"
        )

    at.run()

    assert not at.exception
    assert summary_cards(at) == [
        ("2", "problems found"),  # all_children_online + has_electricity labels
        ("1", "meaning changed, nobody skipped"),
        ("1", "check by hand"),
    ]
    table = next(m.value for m in at.markdown if 'class="sc-table"' in m.value)
    assert "<th>Question</th><th>Example household</th><th>Follow-up</th>" in table
    assert "<th>English (en)</th><th>French (fr)</th>" in table
    assert "online_barriers" in table
    assert 'class="sc-cell-asked">asked<' in table
    assert 'class="sc-cell-skipped">skipped<' in table
    # the table comes before the problem cards
    values = [m.value for m in at.markdown]
    first_card = next(i for i, v in enumerate(values) if 'class="sc-card ' in v)
    assert values.index(table) < first_card
    # nobody skipped is a grey-edged card
    noskip = next(v for v in values if 'class="sc-card sc-card-noskip"' in v)
    assert ">owns_bicycle<" in noskip
