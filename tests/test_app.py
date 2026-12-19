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
from skipcheck.page_style import FAQ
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
    at.session_state["form_name"] = "sample_household.xlsx"
    at.session_state["step"] = step
    return at, form


def goto_step(at, step):
    """Jump straight to a step and redraw the page."""
    at.session_state["step"] = step
    at.run()


def test_confirm_button_confirms_every_pending_question(tmp_path):
    at, form = make_page(tmp_path, step=2)
    at.run()
    assert not at.exception

    next(b for b in at.button if b.label == "Confirm").click()
    at.run()

    assert not at.exception
    after = ReviewFile(tmp_path / "sample_household.review.json")
    for question in form.yes_no_questions:
        decision = after.get(question.name)
        assert decision is not None, question.name
        assert decision.agreed is True
        assert decision.verdict == "SAME MEANING"
    # the Confirm button is replaced by the green "Confirmed by you" badge
    assert not any(b.label == "Confirm" for b in at.button)
    assert any("Confirmed by you" in m.value for m in at.markdown)


def test_confirm_never_touches_a_decision_already_made(tmp_path):
    at, form = make_page(tmp_path, step=2)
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

    next(b for b in at.button if b.label == "Confirm").click()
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


def test_change_a_verdict_buttons_still_set_a_single_verdict(tmp_path):
    at, _form = make_page(tmp_path, step=2)
    at.run()
    assert not at.exception
    next(tg for tg in at.toggle if tg.label == "Change a verdict").set_value(True)
    at.run()
    assert not at.exception
    next(b for b in at.button if b.key == "Meaning changed-all_children_online").click()
    at.run()
    assert not at.exception
    after = ReviewFile(tmp_path / "sample_household.review.json")
    assert after.get("all_children_online").verdict == "MEANING CHANGED"


def test_page_runs_clean_before_any_review(tmp_path):
    at, _form = make_page(tmp_path)
    at.run()
    assert not at.exception
    assert any('class="sc-brand">SkipCheck<' in m.value for m in at.markdown)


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
        def ask(
            self,
            prompt,
            retries=3,
            wait_seconds=0.0,
            busy_waits=(0.0, 0.0, 0.0),
            on_busy=None,
        ):
            return super().ask(
                prompt,
                retries=retries,
                wait_seconds=wait_seconds,
                busy_waits=busy_waits,
                on_busy=on_busy,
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


def summary_line_text(at):
    """The one summary line at the end of the flow, as plain words."""
    for element in at.markdown:
        if 'class="sc-summary-line"' in element.value:
            return re.sub(r"<[^>]+>", "", element.value)
    return ""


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
    goto_step(at, 3)  # Run households

    assert not at.exception
    assert models.calls == 2  # one try plus one retry, then a plain message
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
    goto_step(at, 3)  # Run households

    assert not at.exception
    assert elapsed < 10  # it gave up instead of hanging
    assert models.calls == 2  # one try plus one retry, each cut off at the time limit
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
    goto_step(at, 3)  # Run households

    assert not at.exception
    # Gemini could not be reached for q_recent (no saved answer)...
    assert at.session_state["gemini_unreachable"] == ["q_recent"]
    # ...while q_every came from a saved answer, was tested from its readings
    # and counted, so the reach line must not name it.
    text = "\n".join(page_text(at))
    assert "All 1 household misrouted in the French (fr) version" in text
    assert UNTESTABLE_NOTE in text
    reach = next(c.value for c in at.caption if "Gemini couldn't be reached" in c.value)
    assert "q_recent" in reach
    assert "q_every" not in reach


def test_question_counted_as_a_problem_is_not_also_shown_as_check_by_hand(tmp_path):
    at, form = make_page(tmp_path, step=3)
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
    # has_electricity is shown once, as the Yes/No label problem about light_source
    assert ">has_electricity<" in text
    assert "light_source" in text
    assert "All 1 household misrouted in the French (fr) version" in text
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
    goto_step(at, 3)  # Run households

    assert not at.exception
    assert models.calls == 1  # no extra call for the missing question
    answers = at.session_state["answers"]
    assert answers["q_every"].verdict == "MEANING CHANGED"
    assert answers["q_recent"].verdict == "NEEDS A PERSON TO DECIDE"
    text = "\n".join(page_text(at))
    assert "All 1 household misrouted in the French (fr) version" in text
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
    assert models.calls == 2  # one try plus one retry
    assert at.session_state["gemini_unreachable"] == ["sold_produce"]
    assert any("Gemini couldn't be reached" in e.value for e in at.error)
    goto_step(at, 3)  # step 3 is not ready: no answers yet
    assert [h.value for h in at.header] == ["What does each language actually ask?"]


def test_saved_answers_without_example_answers_make_no_gemini_call(tmp_path, monkeypatch):
    """Every question comes from saved answers: no Gemini request at all, and
    the MEANING CHANGED one without an example household is check by hand."""
    form = make_timeframe_form(tmp_path)
    models = DisconnectingModels()
    at, cache_file = page_for(form, tmp_path, "sold_produce")
    patch_gemini(monkeypatch, models, cache_file)

    at.run()
    assert not at.exception
    assert "Are the Yes/No labels on the right codes?" not in [h.value for h in at.header]

    press_run_meaning_check(at)

    assert not at.exception
    assert models.calls == 0  # no Gemini call: all answers were saved
    assert at.session_state["gemini_unreachable"] == []
    answer = at.session_state["answers"]["sold_produce"]
    assert answer.from_cache is True
    assert answer.example_answers == {}
    line = next(c.value for c in at.caption if c.value.startswith("Checked "))
    assert "(0 Gemini requests: 0 asked Gemini, 1 from saved answers)" in line

    goto_step(at, 3)  # Run households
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
    goto_step(at, 3)
    assert UNTESTABLE_NOTE not in "\n".join(page_text(at))
    goto_step(at, 4)
    assert summary_line_text(at) == (
        "0 flipped questions · 1 swapped Yes/No label · 0 changes with no routing effect"
    )


# --- the mockup look and step flow (sample form, saved answers only) ----------

def test_top_bar_and_step_headings(tmp_path):
    at, _form = make_page(tmp_path, step=1)
    at.run()

    assert not at.exception
    bar = next(m.value for m in at.markdown if 'sc-topbar-inner' in m.value and not m.value.startswith("<style>"))
    assert "sc-logo" not in bar and 'class="sc-brand">SkipCheck<' in bar
    for label in ("Load form", "Check meaning", "Run households", "Yes/No labels"):
        assert label in bar
    assert "sc-step-current" in bar
    assert not any('class="sc-hero"' in m.value for m in at.markdown)
    assert [h.value for h in at.header] == ["Load your survey form"]
    text = "\n".join(page_text(at))
    assert (
        "An XLSForm with English (en) and French (fr) labels. The skip rules are shared."
        in text
    )


def test_upload_step_drop_box_then_file_and_number_cards(tmp_path):
    fresh = AppTest.from_file(str(APP), default_timeout=30)
    fresh.run()
    assert not fresh.exception
    text = "\n".join(page_text(fresh))
    assert "Drop your XLSForm here" in text
    assert ".xlsx · stays on your computer" in text
    assert "sc-drop-icon" in text and "Upload a file" in text  # stacked in the box
    assert next(b for b in fresh.button if b.label == "Try the sample form")
    assert len(fresh.get("file_uploader")) == 1  # the real file input is there
    style = next(m.value for m in fresh.markdown if m.value.startswith("<style>"))
    assert '.st-key-upload-card .st-key-form-upload [data-testid="stFileUploader"]' in style
    assert "opacity: 0" in style

    at, _form = make_page(tmp_path, step=1)
    at.run()
    assert not at.exception
    text = "\n".join(page_text(at))
    assert 'class="sc-file-card"' in text
    assert "sample_household.xlsx" in text and "Sample form · fictional" in text
    assert "XLSX" in text and "✓ Loaded" in text
    assert 'sc-number-value">14<' in text  # questions
    assert 'sc-number-value">2<' in text  # languages
    assert "languages: English (en), French (fr)" in text
    assert 'sc-number-value">5<' in text  # yes/no questions that decide a skip
    assert "yes/no questions decide a skip" in text


def test_meaning_check_table_badges_and_confirm(tmp_path):
    at, _form = make_page(tmp_path, step=2)
    answers = at.session_state["answers"]
    answers["all_children_online"].verdict = "MEANING CHANGED"
    answers["missed_meal"].verdict = "NEEDS A PERSON TO DECIDE"
    at.run()

    assert not at.exception
    assert [h.value for h in at.header] == ["What does each language actually ask?"]
    table = next(m.value for m in at.markdown if 'class="sc-table"' in m.value)
    assert "<th>Question</th><th>English (en) says</th><th>French (fr) says</th>" in table
    assert "<th>Same meaning?</th>" in table
    assert "sc-reading" in table and "quote: who=&#x27;someone&#x27;" in table
    assert "⚠ Flipped" in table and "⚠ Changed" in table and "✓ Same" in table
    assert 'class="sc-row sc-row-flipped"' in table
    # Confirm at the bottom right turns into the green badge once reviewed
    next(b for b in at.button if b.label == "Confirm").click()
    at.run()
    assert not at.exception
    assert not any(b.label == "Confirm" for b in at.button)
    assert any("✓ Confirmed by you" in m.value for m in at.markdown)


def test_households_step_table_and_banners(tmp_path):
    at, _form = make_page(tmp_path, step=3)
    answers = at.session_state["answers"]
    flip = answers["all_children_online"]
    flip.verdict = "MEANING CHANGED"
    flip.readings[EN]["quantity"] = "all"  # French stays "any"
    flip.example_answers = {}
    answers["owns_bicycle"].verdict = "MEANING CHANGED"  # no follow-up depends on it
    for name in ("all_children_online", "owns_bicycle"):
        at.session_state["review"].decide(
            name, "MEANING CHANGED", agreed=False, fingerprint_value="x"
        )

    at.run()

    assert not at.exception
    assert [h.value for h in at.header] == ["What happens to each household?"]
    table = next(m.value for m in at.markdown if 'class="sc-table"' in m.value)
    assert "<th>Household</th><th>Situation</th><th>English (en)</th><th>French (fr)</th>" in table
    assert ">all_children_online<" in table
    assert 'sc-cell-ok' in table and "✓" in table and "Asked online_barriers" in table
    assert 'sc-cell-bad' in table and "✗" in table and "Skipped online_barriers" in table
    text = "\n".join(page_text(at))
    # two households are misrouted in French: the meaning flip above and the
    # sample form's swapped Yes/No labels on has_electricity
    assert (
        "All 2 households misrouted in the French (fr) version — "
        "2 lose a follow-up, 0 are asked one for no reason."
    ) in text
    assert "sc-banner-yellow" in text
    assert "owns_bicycle: meaning changed, but no household is skipped" in text


def test_yes_no_labels_step_banners_and_summary_line(tmp_path):
    at, _form = make_page(tmp_path, step=4)
    answers = at.session_state["answers"]
    flip = answers["all_children_online"]
    flip.verdict = "MEANING CHANGED"
    flip.readings[EN]["quantity"] = "all"
    flip.example_answers = {}
    answers["owns_bicycle"].verdict = "MEANING CHANGED"
    for name in ("all_children_online", "owns_bicycle"):
        at.session_state["review"].decide(
            name, "MEANING CHANGED", agreed=False, fingerprint_value="x"
        )

    at.run()

    assert not at.exception
    assert [h.value for h in at.header] == ["Are the Yes/No labels on the right codes?"]
    table = next(m.value for m in at.markdown if 'class="sc-table"' in m.value)
    assert '<th>Saved as "yes"</th><th>Saved as "no"</th><th>Check</th>' in table
    assert "✓ OK" in table and "✗ Swapped" in table
    assert 'class="sc-row sc-row-swapped"' in table
    assert 'class="sc-label-wrong">Non<' in table
    assert 'class="sc-label-wrong">Oui<' in table
    text = "\n".join(page_text(at))
    assert (
        "French (fr): the label “Non” means “No” but is saved on the “yes” code."
    ) in text
    assert "sc-banner-red" in text
    assert summary_line_text(at) == (
        "1 flipped question · 1 swapped Yes/No label · 1 change with no routing effect"
    )


def test_light_dark_switch_starts_light_and_keeps_place_and_data(tmp_path):
    at, form = make_page(tmp_path, step=2)
    answers = at.session_state["answers"]
    answers["all_children_online"].verdict = "MEANING CHANGED"
    at.run()

    assert not at.exception
    style = next(m.value for m in at.markdown if m.value.startswith("<style>"))
    # light mode first, like the design mockup
    assert "#f5f6fa" in style and "#0b0f17" not in style
    assert "prefers-color-scheme" not in style
    assert "fonts.googleapis.com/css2?family=Inter" in style
    assert "border: 2px dashed" in style
    assert "animation: sc-bg" in style  # slow gradient background
    toggle = next(b for b in at.button if b.key == "theme-toggle")
    assert toggle.label == "🌙"

    toggle.click()
    at.run()

    assert not at.exception
    style = next(m.value for m in at.markdown if m.value.startswith("<style>"))
    assert "#0b0f17" in style and "#f5f6fa" not in style  # dark palette
    assert next(b for b in at.button if b.key == "theme-toggle").label == "☀️"
    # the user stays on the same step with the same data
    assert at.session_state["step"] == 2
    assert [h.value for h in at.header] == ["What does each language actually ask?"]
    assert at.session_state["answers"]["all_children_online"].verdict == "MEANING CHANGED"
    assert 'class="sc-row sc-row-flipped"' in next(
        m.value for m in at.markdown if 'class="sc-table"' in m.value
    )

    next(b for b in at.button if b.key == "theme-toggle").click()
    at.run()
    assert not at.exception
    style = next(m.value for m in at.markdown if m.value.startswith("<style>"))
    assert "#f5f6fa" in style and "#0b0f17" not in style


# --- step flow: locked pills, Back/Next, sample button, FAQ -------------------

def test_step_bar_locks_steps_not_ready_with_short_reasons(tmp_path):
    fresh = AppTest.from_file(str(APP), default_timeout=30)
    fresh.run()
    assert not fresh.exception
    bar = next(m.value for m in fresh.markdown if 'sc-topbar-inner' in m.value and not m.value.startswith("<style>"))
    assert "sc-step-current" in bar
    assert bar.count("Load a form first") == 4  # steps 2, 3, 4 and 5
    assert next(b for b in fresh.button if b.label == "Next").disabled
    assert next(b for b in fresh.button if b.label == "Back").disabled

    at, _form = make_page(tmp_path, step=1)  # answers ready, nothing reviewed yet
    at.run()
    bar = next(m.value for m in at.markdown if 'sc-topbar-inner' in m.value and not m.value.startswith("<style>"))
    assert "Confirm the readings first" in bar
    assert "sc-step-done" not in bar  # still on step 1
    assert not next(b for b in at.button if b.label == "Next").disabled


def test_back_and_next_buttons_walk_through_the_steps_one_at_a_time(tmp_path):
    at, _form = make_page(tmp_path, step=1)
    at.run()

    assert not at.exception
    assert [h.value for h in at.header] == ["Load your survey form"]
    assert next(b for b in at.button if b.label == "Back").disabled
    next(b for b in at.button if b.label == "Next").click()
    at.run()
    assert [h.value for h in at.header] == ["What does each language actually ask?"]

    # step 3 is greyed out until the readings are confirmed
    assert next(b for b in at.button if b.label == "Next").disabled
    bar = next(m.value for m in at.markdown if 'sc-topbar-inner' in m.value and not m.value.startswith("<style>"))
    assert "Confirm the readings first" in bar
    next(b for b in at.button if b.label == "Confirm").click()
    at.run()
    assert not next(b for b in at.button if b.label == "Next").disabled

    next(b for b in at.button if b.label == "Next").click()
    at.run()
    assert [h.value for h in at.header] == ["What happens to each household?"]
    next(b for b in at.button if b.label == "Next").click()
    at.run()
    assert [h.value for h in at.header] == ["Are the Yes/No labels on the right codes?"]

    next(b for b in at.button if b.label == "Back").click()
    at.run()
    assert [h.value for h in at.header] == ["What happens to each household?"]


def test_try_the_sample_form_loads_the_sample_and_uses_saved_answers(
    tmp_path, monkeypatch
):
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.run()
    next(b for b in at.button if b.label == "Try the sample form").click()
    at.run()

    assert not at.exception
    assert at.session_state["step"] == 2
    assert [h.value for h in at.header] == ["What does each language actually ask?"]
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

    goto_step(at, 1)
    text = "\n".join(page_text(at))
    assert "sample_household.xlsx" in text and "✓ Loaded" in text


def test_faq_at_the_bottom_is_an_accordion_with_a_footer(tmp_path):
    at, _form = make_page(tmp_path)
    at.run()

    assert not at.exception
    assert not any(b.label == "FAQ" for b in at.button)  # no top button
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


def test_next_reason_is_only_a_tooltip_and_no_text_on_page(tmp_path):
    at, _form = make_page(tmp_path, step=2)  # step 3 is locked until confirmed
    at.run()

    assert not at.exception
    next_button = next(b for b in at.button if b.label == "Next")
    assert next_button.disabled
    assert next_button.help == "Confirm the readings first"  # hover tooltip only
    assert not any("Next:" in c.value for c in at.caption)
    assert "Next: Confirm the readings first" not in "\n".join(page_text(at))


def test_faq_expand_all_and_collapse_all(tmp_path):
    at, _form = make_page(tmp_path)
    at.run()
    faq_questions = [question for question, _answer in FAQ]

    next(b for b in at.button if b.label == "Expand all").click()
    at.run()
    assert not at.exception
    faq = [e for e in at.expander if e.label in faq_questions]
    assert len(faq) == 8 and all(e.proto.expanded for e in faq)

    next(b for b in at.button if b.label == "Collapse all").click()
    at.run()
    assert not at.exception
    faq = [e for e in at.expander if e.label in faq_questions]
    assert len(faq) == 8 and all(not e.proto.expanded for e in faq)


def test_upload_box_uses_the_stretched_file_uploader_wrapper():
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.run()
    assert not at.exception
    uploaders = at.get("file_uploader")
    assert len(uploaders) == 1
    assert uploaders[0].key == "form-upload"  # the wrapper the CSS stretches
    style = next(m.value for m in at.markdown if m.value.startswith("<style>"))
    assert ".st-key-upload-card .st-key-form-upload" in style
    assert "opacity: 0" in style
    # the sample button is outside the box and still there
    assert next(b for b in at.button if b.label == "Try the sample form")


def test_change_a_verdict_labels_ai_and_user_badges_and_readable_note(tmp_path):
    at, _form = make_page(tmp_path, step=2)
    answers = at.session_state["answers"]
    answers["all_children_online"].example_household = "Two children, one online."
    at.session_state["review"].decide(
        "all_children_online", "MEANING CHANGED", agreed=False, fingerprint_value="x"
    )
    at.run()
    assert not at.exception
    next(tg for tg in at.toggle if tg.label == "Change a verdict").set_value(True)
    at.run()
    assert not at.exception
    text = "\n".join(page_text(at))
    # the AI's verdict and the user's own decision are labelled separately
    assert "AI said: Same meaning" in text
    assert "You said: Meaning changed" in text
    assert "You said: not decided yet" in text  # an undecided question
    # the example household is a readable note, not a pale caption
    assert 'class="sc-note">AI&#x27;s example household: Two children, one online.<' in text
    assert not any("example household" in c.value for c in at.caption)
    # the decision box uses plain words
    assert any(
        "Your decision: Meaning changed (you changed it)" in s.value for s in at.success
    )


# --- 5. Fix the wording and run again -----------------------------------------

def page_ready_to_fix(tmp_path):
    """The sample form at step 5 with all_children_online confirmed as
    MEANING CHANGED (every child vs at least one), so one household is
    misrouted before the fix."""
    at, form = make_page(tmp_path, step=5)
    answers = at.session_state["answers"]
    flip = answers["all_children_online"]
    flip.verdict = "MEANING CHANGED"
    flip.readings[EN]["quantity"] = "all"  # French stays "any"
    flip.example_answers = {}
    at.session_state["review"].decide(
        "all_children_online", "MEANING CHANGED", agreed=False, fingerprint_value="x"
    )
    return at, form


def input_by_key(at, key):
    return next(t for t in at.text_input if t.key == key)


def test_run_households_has_a_button_to_the_fix_step(tmp_path):
    at, _form = make_page(tmp_path, step=2)
    at.run()
    next(b for b in at.button if b.label == "Confirm").click()  # unlocks step 3
    at.run()
    goto_step(at, 3)
    assert not at.exception
    next(b for b in at.button if b.key == "go-fix").click()
    at.run()
    assert not at.exception
    assert at.session_state["step"] == 5
    assert [h.value for h in at.header] == ["Fix the wording and run again"]


def test_fix_step_rechecks_one_question_with_one_gemini_call_and_shows_before_after(
    tmp_path, monkeypatch
):
    form = read_form(SAMPLE)
    models = ReplyingModels(lambda prompt: reply_json(form.languages, "SAME MEANING"))
    cache_file = tmp_path / "cache.json"
    at, _form = page_ready_to_fix(tmp_path)
    patch_gemini(monkeypatch, models, cache_file)
    at.run()

    assert not at.exception
    original = next(
        q for q in form.yes_no_questions if q.name == "all_children_online"
    ).labels[FR]
    box = input_by_key(at, f"fix-meaning-all_children_online-{FR}")
    assert box.value == original  # the translated wording is in an editable box
    text = "\n".join(page_text(at))
    assert f"{EN}: " in text  # the source wording is shown below the box
    assert "Your file is never changed" in text  # the step subtitle says so

    box.set_value("Au moins un enfant de votre ménage peut-il accéder à Internet ?")
    next(b for b in at.button if b.key == "fix-meaning-run-all_children_online").click()
    at.run()

    assert not at.exception
    assert models.calls == 1  # one Gemini request for that one question only
    assert models.prompts[0].count("Question name:") == 1
    assert "Question name: all_children_online" in models.prompts[0]
    assert "Au moins un enfant de votre ménage peut-il accéder à Internet ?" in models.prompts[0]
    # the new answer was saved to the cache
    saved = json.loads(cache_file.read_text(encoding="utf-8"))
    assert len(saved) == 1
    text = "\n".join(page_text(at))
    assert "Before: 1 household skipped. After: 0 skipped." in text
    assert f"{EN} and {FR} now ask the same question" in text
    # the uploaded form is untouched and no download is offered
    after_form = at.session_state["form"]
    assert next(
        q for q in after_form.yes_no_questions if q.name == "all_children_online"
    ).labels[FR] == original
    assert len(at.get("download_button")) == 0
    assert not any("download" in b.label.lower() for b in at.button)


def test_fix_step_shows_a_calm_message_on_the_daily_limit(tmp_path, monkeypatch):
    from google.genai.errors import ClientError

    class DailyLimitModels:
        def __init__(self):
            self.calls = 0

        def generate_content(self, **kwargs):
            self.calls += 1
            raise ClientError(
                429,
                {
                    "error": {
                        "message": (
                            "Quota exceeded for metric: generate_content_"
                            "free_tier_requests, limit: 20. Generate content "
                            "requests per day limit exceeded on Free Tier. "
                            "Please retry in 20h58m37s. 'retryDelay': '75517s'"
                        )
                    }
                },
                None,
            )

    models = DailyLimitModels()
    at, _form = page_ready_to_fix(tmp_path)
    patch_gemini(monkeypatch, models, tmp_path / "cache.json")
    at.run()
    assert not at.exception

    input_by_key(at, f"fix-meaning-all_children_online-{FR}").set_value("New wording?")
    next(b for b in at.button if b.key == "fix-meaning-run-all_children_online").click()
    at.run()

    assert not at.exception
    assert models.calls == 1  # fails at once, no retries
    calm = "\n".join(i.value for i in at.info)
    assert "free daily limit is used up" in calm
    assert "after the reset" in calm
    assert "20 hours 58 minutes" in calm
    assert not at.error  # not a scary red error
    assert at.session_state.get("fix_results", {}) == {}


def test_fix_step_label_fix_shows_before_and_after_without_gemini(tmp_path, monkeypatch):
    models = DisconnectingModels()
    at, form = make_page(tmp_path, step=5)
    patch_gemini(monkeypatch, models, tmp_path / "cache.json")
    at.run()
    assert not at.exception

    yes_key = f"fix-label-has_electricity-{FR}-yes"
    no_key = f"fix-label-has_electricity-{FR}-no"
    assert input_by_key(at, yes_key).value == "Non"
    assert input_by_key(at, no_key).value == "Oui"
    input_by_key(at, yes_key).set_value("Oui")
    input_by_key(at, no_key).set_value("Non")
    next(b for b in at.button if b.key == f"fix-label-run-has_electricity-{FR}").click()
    at.run()

    assert not at.exception
    assert models.calls == 0  # the label check needs no Gemini
    text = "\n".join(page_text(at))
    assert "Before: 1 household skipped. After: 0 skipped." in text
    assert "the Yes/No labels now sit on the right codes" in text
    # the uploaded form is untouched
    assert at.session_state["form"].choice_lists["yes_no_dk"]["yes"][FR] == "Non"
    assert form.choice_lists["yes_no_dk"]["yes"][FR] == "Non"
    assert len(at.get("download_button")) == 0


def test_faq_header_has_title_left_and_active_half_highlighted(tmp_path):
    at, _form = make_page(tmp_path)
    at.run()
    assert not at.exception
    assert "Frequently asked questions" in [s.value for s in at.subheader]
    buttons = {b.label: b for b in at.button if b.label in ("Expand all", "Collapse all")}
    # everything is closed at first, so Collapse all is the active half
    assert buttons["Collapse all"].proto.type == "primary"
    assert buttons["Expand all"].proto.type == "tertiary"

    buttons["Expand all"].click()
    at.run()
    assert not at.exception
    buttons = {b.label: b for b in at.button if b.label in ("Expand all", "Collapse all")}
    assert buttons["Expand all"].proto.type == "primary"
    assert buttons["Collapse all"].proto.type == "tertiary"

    buttons["Collapse all"].click()
    at.run()
    buttons = {b.label: b for b in at.button if b.label in ("Expand all", "Collapse all")}
    assert buttons["Collapse all"].proto.type == "primary"


def test_fix_step_retries_busy_503_and_shows_trying_again_while_waiting(
    tmp_path, monkeypatch
):
    import streamlit
    from google.genai.errors import ClientError

    form = read_form(SAMPLE)

    class BusyThenOkModels:
        def __init__(self):
            self.calls = 0

        def generate_content(self, **kwargs):
            self.calls += 1
            if self.calls <= 2:
                raise ClientError(
                    503, {"error": {"message": "The model is overloaded."}}, None
                )
            return type("Reply", (), {"text": reply_json(form.languages, "SAME MEANING")})()

    models = BusyThenOkModels()
    at, _form = page_ready_to_fix(tmp_path)
    patch_gemini(monkeypatch, models, tmp_path / "cache.json")
    shown = []
    real_empty = streamlit.empty

    class RecordingBox:
        def __init__(self, inner):
            self._inner = inner

        def info(self, text, *args, **kwargs):
            shown.append(text)
            return self._inner.info(text, *args, **kwargs)

        def __getattr__(self, name):
            return getattr(self._inner, name)

    monkeypatch.setattr(
        streamlit, "empty", lambda *a, **k: RecordingBox(real_empty(*a, **k))
    )
    at.run()
    assert not at.exception
    input_by_key(at, f"fix-meaning-all_children_online-{FR}").set_value(
        "Votre ménage a-t-il accès à Internet à domicile pour chaque enfant ?"
    )
    next(b for b in at.button if b.key == "fix-meaning-run-all_children_online").click()
    at.run()

    assert not at.exception
    assert models.calls == 3  # two 503s, then an answer
    assert shown == ["Gemini is busy, trying again...", "Gemini is busy, trying again..."]
    text = "\n".join(page_text(at))
    assert "Before: 1 household skipped. After: 0 skipped." in text
    assert "Gemini is busy right now" not in text
    assert not any("busy" in i.value.lower() for i in at.info)


def test_fix_step_busy_message_keeps_wording_and_clears_on_a_later_success(
    tmp_path, monkeypatch
):
    from google.genai.errors import ClientError

    form = read_form(SAMPLE)

    class BusyModels:
        def __init__(self):
            self.calls = 0
            self.busy = True

        def generate_content(self, **kwargs):
            self.calls += 1
            if self.busy:
                raise ClientError(
                    503, {"error": {"message": "The model is overloaded."}}, None
                )
            return type("Reply", (), {"text": reply_json(form.languages, "SAME MEANING")})()

    models = BusyModels()
    at, _form = page_ready_to_fix(tmp_path)
    patch_gemini(monkeypatch, models, tmp_path / "cache.json")
    at.run()
    assert not at.exception
    box_key = f"fix-meaning-all_children_online-{FR}"
    input_by_key(at, box_key).set_value("Nouvelle formulation pour la question ?")
    run_button = next(
        b for b in at.button if b.key == "fix-meaning-run-all_children_online"
    )
    run_button.click()
    at.run()

    assert not at.exception
    assert models.calls == 4  # one try plus three retries, then give up
    calm = "\n".join(i.value for i in at.info)
    assert calm == (
        "Gemini is busy right now. Your wording is kept. "
        "Press Run again in a few minutes."
    )
    text = "\n".join(page_text(at))
    assert "running the same command" not in text
    assert "same command" not in text
    # the edited wording is kept in the box
    assert input_by_key(at, box_key).value == "Nouvelle formulation pour la question ?"

    # a later Run again succeeds: the old message is gone
    models.busy = False
    next(b for b in at.button if b.key == "fix-meaning-run-all_children_online").click()
    at.run()

    assert not at.exception
    assert not any("busy" in i.value.lower() for i in at.info)
    text = "\n".join(page_text(at))
    assert "Gemini is busy right now" not in text
    assert "Before: 1 household skipped. After: 0 skipped." in text
    assert input_by_key(at, box_key).value == "Nouvelle formulation pour la question ?"


def test_fix_step_clears_the_old_result_when_a_new_run_again_errors(
    tmp_path, monkeypatch
):
    from google.genai.errors import ClientError

    form = read_form(SAMPLE)

    class BusySwitchModels:
        def __init__(self):
            self.calls = 0
            self.busy = False

        def generate_content(self, **kwargs):
            self.calls += 1
            if self.busy:
                raise ClientError(
                    503, {"error": {"message": "The model is overloaded."}}, None
                )
            return type("Reply", (), {"text": reply_json(form.languages, "SAME MEANING")})()

    models = BusySwitchModels()
    at, _form = page_ready_to_fix(tmp_path)
    patch_gemini(monkeypatch, models, tmp_path / "cache.json")
    at.run()
    box_key = f"fix-meaning-all_children_online-{FR}"
    input_by_key(at, box_key).set_value("Première formulation corrigée ?")
    next(b for b in at.button if b.key == "fix-meaning-run-all_children_online").click()
    at.run()
    text = "\n".join(page_text(at))
    assert "Before: 1 household skipped. After: 0 skipped." in text
    assert f"{EN} and {FR} now ask the same question" in text

    # A second Run again with a new wording hits a busy Gemini: the old
    # result box must not sit next to the new error.
    models.busy = True
    input_by_key(at, box_key).set_value("Deuxième formulation corrigée ?")
    next(b for b in at.button if b.key == "fix-meaning-run-all_children_online").click()
    at.run()

    assert not at.exception
    text = "\n".join(page_text(at))
    assert "Before: 1 household skipped. After: 0 skipped." not in text
    assert "now ask the same question" not in text
    assert "Before:" not in text
    calm = "\n".join(i.value for i in at.info)
    assert calm == (
        "Gemini is busy right now. Your wording is kept. "
        "Press Run again in a few minutes."
    )
    assert input_by_key(at, box_key).value == "Deuxième formulation corrigée ?"


def test_main_meaning_check_retries_a_busy_gemini_and_shows_the_notice(
    tmp_path, monkeypatch
):
    import streamlit
    from google.genai.errors import ClientError

    form = read_form(SAMPLE)

    class BusyOnceModels:
        def __init__(self):
            self.calls = 0

        def generate_content(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                raise ClientError(
                    504, {"error": {"message": "Deadline exceeded"}}, None
                )
            return type("Reply", (), {"text": batch_reply_for(kwargs["contents"])})()

    models = BusyOnceModels()
    at, cache_file = page_for(
        form, tmp_path, "all_children_online", omit={"all_children_online"}
    )
    patch_gemini(monkeypatch, models, cache_file)
    texts = []
    real_progress = streamlit.progress

    class RecordingProgress:
        def __init__(self, inner):
            self._inner = inner

        def progress(self, value, text=None):
            if text is not None:
                texts.append(text)
            return self._inner.progress(value, text=text)

        def __getattr__(self, name):
            return getattr(self._inner, name)

    monkeypatch.setattr(
        streamlit, "progress", lambda *a, **k: RecordingProgress(real_progress(*a, **k))
    )
    at.run()
    press_run_meaning_check(at)

    assert not at.exception
    assert models.calls == 2  # one 504, then an answer
    assert "Gemini is busy, trying again..." in texts
    assert not at.error
    assert at.session_state["answers"]["all_children_online"].verdict == "SAME MEANING"


def test_main_meaning_check_that_stays_busy_shows_the_calm_message(
    tmp_path, monkeypatch
):
    from google.genai.errors import ClientError

    form = read_form(SAMPLE)

    class AlwaysBusyModels:
        def __init__(self):
            self.calls = 0

        def generate_content(self, **kwargs):
            self.calls += 1
            raise ClientError(502, {"error": {"message": "Bad gateway"}}, None)

    models = AlwaysBusyModels()
    at, cache_file = page_for(
        form, tmp_path, "all_children_online", omit={"all_children_online"}
    )
    patch_gemini(monkeypatch, models, cache_file)
    at.run()
    press_run_meaning_check(at)

    assert not at.exception
    assert models.calls == 4  # one try plus three retries
    errors = "\n".join(e.value for e in at.error)
    assert errors == (
        "Gemini is busy right now. Your wording is kept. "
        "Press Run again in a few minutes."
    )
    assert "Check that the key" not in errors
    assert at.session_state["gemini_unreachable"] == ["all_children_online"]


def test_fix_step_retries_a_timeout_like_busy_and_shows_trying_again(
    tmp_path, monkeypatch
):
    import streamlit

    form = read_form(SAMPLE)

    class SlowOnceModels:
        def __init__(self):
            self.calls = 0

        def generate_content(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                time.sleep(0.3)  # longer than the test time limit of 0.05 s
            return type("Reply", (), {"text": reply_json(form.languages, "SAME MEANING")})()

    models = SlowOnceModels()
    at, _form = page_ready_to_fix(tmp_path)
    patch_gemini(monkeypatch, models, tmp_path / "cache.json")
    shown = []
    real_empty = streamlit.empty

    class RecordingBox:
        def __init__(self, inner):
            self._inner = inner

        def info(self, text, *args, **kwargs):
            shown.append(text)
            return self._inner.info(text, *args, **kwargs)

        def __getattr__(self, name):
            return getattr(self._inner, name)

    monkeypatch.setattr(
        streamlit, "empty", lambda *a, **k: RecordingBox(real_empty(*a, **k))
    )
    at.run()
    assert not at.exception
    input_by_key(at, f"fix-meaning-all_children_online-{FR}").set_value(
        "Votre ménage a-t-il accès à Internet à domicile pour chaque enfant ?"
    )
    next(b for b in at.button if b.key == "fix-meaning-run-all_children_online").click()
    at.run()

    assert not at.exception
    assert models.calls == 2  # one timeout, then an answer
    assert shown == ["Gemini is busy, trying again..."]
    text = "\n".join(page_text(at))
    assert "Before: 1 household skipped. After: 0 skipped." in text
    assert "couldn't be reached" not in text


def test_fix_step_dropped_connection_says_press_run_again(tmp_path, monkeypatch):
    models = DisconnectingModels()
    at, _form = page_ready_to_fix(tmp_path)
    patch_gemini(monkeypatch, models, tmp_path / "cache.json")
    at.run()
    assert not at.exception
    input_by_key(at, f"fix-meaning-all_children_online-{FR}").set_value(
        "Nouvelle formulation pour la question ?"
    )
    next(b for b in at.button if b.key == "fix-meaning-run-all_children_online").click()
    at.run()

    assert not at.exception
    assert models.calls == 2  # one try plus one retry
    calm = "\n".join(i.value for i in at.info)
    assert calm == (
        "Gemini couldn't be reached: the connection dropped or timed out. "
        "Nothing was saved for that question, so press Run again."
    )
    assert "same command" not in calm


# --- the Gemini request counter on the page ------------------------------------

def test_page_shows_requests_left_and_warns_when_three_or_fewer_are_left(tmp_path):
    from skipcheck import meaning_check

    at, _form = make_page(tmp_path, step=2)
    at.run()
    assert not at.exception
    text = "\n".join(page_text(at))
    assert "Gemini requests left today: about 20 of 20" in text
    assert not any("left today" in w.value for w in at.warning)

    # 17 used -> 3 left: gentle warning before Run meaning check
    meaning_check.record_request(17)
    at.run()
    text = "\n".join(page_text(at))
    assert "Gemini requests left today: about 3 of 20" in text
    warn = "\n".join(w.value for w in at.warning)
    assert "Only about 3 Gemini requests left today" in warn
    assert "midnight Pacific time (9 AM Lagos)" in warn

    # 19 used -> 1 left: warns before Run again on the fix step
    meaning_check.record_request(2)
    at2, _form = page_ready_to_fix(tmp_path)
    at2.run()
    assert "about 1 of 20" in "\n".join(page_text(at2))
    assert any(
        "Only about 1 Gemini request left today" in w.value for w in at2.warning
    )

    # 20 used -> 0 left: says no requests are left
    meaning_check.record_request(1)
    at2.run()
    assert "about 0 of 20" in "\n".join(page_text(at2))
    assert any("No Gemini requests left today" in w.value for w in at2.warning)


def test_requests_left_line_drops_after_a_fake_run_with_retries(tmp_path, monkeypatch):
    from google.genai.errors import ClientError

    form = read_form(SAMPLE)

    class BusyTwiceModels:
        def __init__(self):
            self.calls = 0

        def generate_content(self, **kwargs):
            self.calls += 1
            if self.calls <= 2:
                raise ClientError(503, {"error": {"message": "busy"}}, None)
            return type("Reply", (), {"text": reply_json(form.languages, "SAME MEANING")})()

    models = BusyTwiceModels()
    at, _form = page_ready_to_fix(tmp_path)
    patch_gemini(monkeypatch, models, tmp_path / "cache.json")
    at.run()
    assert "Gemini requests left today: about 20 of 20" in "\n".join(page_text(at))

    input_by_key(at, f"fix-meaning-all_children_online-{FR}").set_value(
        "Votre ménage a-t-il accès à Internet à domicile pour chaque enfant ?"
    )
    next(b for b in at.button if b.key == "fix-meaning-run-all_children_online").click()
    at.run()

    assert not at.exception
    assert models.calls == 3  # two 503s, then an answer
    text = "\n".join(page_text(at))
    assert "Gemini requests left today: about 17 of 20" in text
    assert "Before: 1 household skipped. After: 0 skipped." in text


def test_daily_limit_error_sets_requests_left_to_zero_on_the_page(tmp_path, monkeypatch):
    from google.genai.errors import ClientError

    class DailyLimitModels:
        def __init__(self):
            self.calls = 0

        def generate_content(self, **kwargs):
            self.calls += 1
            raise ClientError(
                429,
                {
                    "error": {
                        "message": (
                            "Generate content requests per day limit exceeded on "
                            "Free Tier. Please retry in 20h58m37s."
                        )
                    }
                },
                None,
            )

    models = DailyLimitModels()
    at, _form = page_ready_to_fix(tmp_path)
    patch_gemini(monkeypatch, models, tmp_path / "cache.json")
    at.run()
    input_by_key(at, f"fix-meaning-all_children_online-{FR}").set_value(
        "Nouvelle formulation pour la question ?"
    )
    next(b for b in at.button if b.key == "fix-meaning-run-all_children_online").click()
    at.run()

    assert not at.exception
    assert models.calls == 1
    assert "Gemini requests left today: about 0 of 20" in "\n".join(page_text(at))
    assert any("No Gemini requests left today" in w.value for w in at.warning)
    assert any("free daily limit is used up" in i.value for i in at.info)
