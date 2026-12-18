"""Test a corrected wording or Yes/No label without changing the form.

Pure logic, no screen: the Fix wording step on the page calls these
functions.  The uploaded form and its review decisions are never edited;
a corrected wording is checked with one Gemini request (saved to the same
answer cache as every other answer), and then the households for that one
question are run again to show the count before and after.
"""

from copy import deepcopy
from dataclasses import dataclass, replace

from skipcheck import meaning_check
from skipcheck.label_check import check_labels
from skipcheck.simulation import simulate, simulate_label_flips


@dataclass
class FixResult:
    """What one "Run again" test concluded for a question."""

    kind: str  # "meaning" or "label"
    question: str
    language: str  # the language whose label was fixed ("" for meaning)
    labels: dict  # the edited labels (language -> text, or "yes"/"no" -> text)
    before: int  # households skipped before the fix
    after: int  # households skipped after the fix
    verdict: str = ""  # Gemini's new verdict for the edited wording
    from_cache: bool = False  # True when the edited wording was already saved
    note: str = ""  # extra plain words, e.g. when no follow-up depends on it


def misrouted_count(findings, question_name) -> int:
    """How many example households are misrouted for one question."""
    count = 0
    for finding in findings:
        if finding.question != question_name:
            continue
        if finding.kind not in ("routing", "label_routing"):
            continue
        for household in finding.households:
            patterns = {tuple(asked) for asked in household.asked.values()}
            if len(patterns) > 1:
                count += 1
    return count


def before_after_text(before: int, after: int) -> str:
    """The plain before-and-after sentence, e.g. "Before: 12 households
    skipped. After: 0 skipped."."""
    word = "household" if before == 1 else "households"
    return f"Before: {before} {word} skipped. After: {after} skipped."


def _example_resolver(answers):
    def resolver(question):
        answer = answers.get(question.name)
        if answer is None:
            return None
        return answer.example_answers or None

    return resolver


def _question_named(form, question_name):
    for question in form.yes_no_questions:
        if question.name == question_name:
            return question
    raise KeyError(f"no yes/no question named {question_name!r} on this form")


def fix_meaning(
    form,
    review,
    answers,
    question_name,
    new_labels,
    cache_path,
    make_client=None,
    on_busy=None,
):
    """Re-check one edited wording with Gemini and re-run its households.

    Returns (FixResult, None) on success, or (None, plain message) when
    Gemini could not be asked (for example the free daily limit is used
    up, or Gemini stayed busy after retrying).  "on_busy(try, wait)" is
    called while waiting to retry a busy Gemini.  The original question,
    form and review are never changed.
    """
    question = _question_named(form, question_name)
    options = form.choice_lists.get(question.choice_list, {})
    before_findings = simulate(
        form,
        review,
        answers,
        only={question_name},
        example_resolver=_example_resolver(answers),
    )
    before = misrouted_count(before_findings, question_name)

    edited = replace(question, labels=dict(new_labels))
    checker = meaning_check.MeaningChecker(cache_path, make_client=make_client)
    try:
        new_answer = checker.check(edited, options, on_busy=on_busy)
    except RuntimeError as error:
        return None, str(error)

    after_answers = dict(answers)
    after_answers[question_name] = new_answer
    after_review = deepcopy(review)
    after_review.decide(
        question_name, new_answer.verdict, agreed=True, fingerprint_value="fix test"
    )
    after_findings = simulate(
        form,
        after_review,
        after_answers,
        only={question_name},
        example_resolver=_example_resolver(after_answers),
    )
    after = misrouted_count(after_findings, question_name)

    note = ""
    if new_answer.verdict == "MEANING CHANGED" and after == 0:
        note = "The wording still means something different, but no household is skipped."
    elif new_answer.verdict == "NEEDS A PERSON TO DECIDE":
        note = "Gemini now says a person should decide."
    return (
        FixResult(
            kind="meaning",
            question=question_name,
            language="",
            labels=dict(new_labels),
            before=before,
            after=after,
            verdict=new_answer.verdict,
            from_cache=new_answer.from_cache,
            note=note,
        ),
        None,
    )


def fix_label(form, question_name, language, new_labels, review=None, answers=None):
    """Test edited Yes/No labels for one language and re-run its households.

    "new_labels" maps the answer codes ("yes", "no") to the new label text.
    No Gemini request is needed: the Yes/No check uses its built-in word
    list.  The original form is never changed.
    """
    before = misrouted_count(
        simulate_label_flips(form, only={question_name}), question_name
    )

    new_form = deepcopy(form)
    question = _question_named(new_form, question_name)
    options = new_form.choice_lists.get(question.choice_list, {})
    for code, text in new_labels.items():
        if code in options:
            options[code][language] = text
    after = misrouted_count(
        simulate_label_flips(new_form, only={question_name}), question_name
    )
    flips, _notes = check_labels(new_form)
    still_swapped = any(
        flip.question == question_name and flip.language == language
        for flip in flips
    )
    note = ""
    if after > 0 or still_swapped:
        note = "These labels still sit on the wrong codes."
    return FixResult(
        kind="label",
        question=question_name,
        language=language,
        labels=dict(new_labels),
        before=before,
        after=after,
        note=note,
    )
