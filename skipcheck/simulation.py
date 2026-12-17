"""Simulate example households through an XLSForm's skip rules.

Pure logic: no printing and no Gemini calls.  The screen that shows the
results is simulate_households.py.

For every yes/no question the person confirmed as MEANING CHANGED, a
"distinguishing household" is built: a made-up state of facts under which
the languages' readings give different answers.  Each answer is stored as
a code ('yes' or 'no'); those codes are then run through the form's real
relevant rules to see which follow-ups the household gets in each language.

When a follow-up rule mentions other questions too (for example
``${missed_meal} = 'yes' and ${head_working} = 'no'``), those other
questions are assumed to answer whatever keeps their part of the rule
open, so one question's effect is seen on its own.
"""

from dataclasses import dataclass, field

from skipcheck.form_reader import parse_relevant
from skipcheck.label_check import check_labels, stored_code_meaning

# How a positive reading answers each state of facts, by quantity.
#   state "all":  everyone in the group has the thing
#   state "some": some do and some don't
#   state "none": nobody does
_POSITIVE = {
    "all": {"all": "yes", "any": "yes", "none": "no"},
    "some": {"all": "no", "any": "yes", "none": "no"},
    "none": {"all": "no", "any": "no", "none": "yes"},
}
# A negative reading asks about the opposite of the thing, so it is answered
# as if the state of facts were turned inside out.
_COMPLEMENT = {"all": "none", "some": "some", "none": "all"}

# Tried in this order; the first state where the languages disagree wins.
_STATE_ORDER = ["some", "all", "none", "true", "false"]

# What a MEANING CHANGED question says when no test SkipCheck can run shows
# the difference.
UNTESTABLE_NOTE = (
    "The meaning changed in a way SkipCheck can't test automatically yet. "
    "Please check this one by hand."
)


@dataclass
class Household:
    """One made-up household and what happens to it in each language."""

    state: str
    description: str
    example: str  # the AI's own example sentence, if it gave one
    codes: dict[str, str]  # language -> stored answer code
    asked: dict[str, list[str]]  # language -> follow-up questions asked


@dataclass
class Finding:
    """What the simulation concluded about one yes/no question."""

    question: str
    confirmed: str  # the verdict the person confirmed
    kind: str  # routing / same_routing / no_skip / needs_person / unclear / unreviewed
    households: list[Household] = field(default_factory=list)
    note: str = ""


def results_breakdown(findings, label_findings) -> dict:
    """Group findings the way the results screen shows them, worst first.

    Only a household getting the wrong follow-up counts as a problem:
    meaning flips and label problems.  "Nobody skipped" and "needs a
    person" are listed separately and not counted.  A question already
    counted as a problem is not also listed in "other" as check-by-hand.
    """
    meaning_flips = [f for f in findings if f.kind == "routing"]
    label_problems = [f for f in label_findings if f.kind == "label_routing"]
    counted = {f.question for f in meaning_flips} | {f.question for f in label_problems}
    return {
        "meaning_flips": meaning_flips,
        "label_problems": label_problems,
        "nobody_skipped": [f for f in findings if f.kind == "no_skip"],
        "needs_person": [f for f in findings if f.kind == "needs_person"],
        "other": [
            f
            for f in list(findings) + list(label_findings)
            if f.kind in ("unclear", "unreviewed", "same_routing", "label_same_routing")
            and not (f.kind == "unclear" and f.question in counted)
        ],
    }


def problem_total(breakdown: dict) -> int:
    """Problems where a household gets the wrong follow-up question."""
    return len(breakdown["meaning_flips"]) + len(breakdown["label_problems"])


def problem_total_text(total: int) -> str:
    return "1 problem found" if total == 1 else f"{total} problems found"


def unreviewed_text(count: int) -> str:
    """The line shown while questions are still waiting for a decision."""
    if count == 0:
        return ""
    if count == 1:
        return "1 question still needs your review and is not counted yet."
    return f"{count} questions still need your review and are not counted yet."


def answer_for_state(state, reading):
    """The answer ('yes'/'no') a reading gives in a state of facts, or None.

    States "all", "some" and "none" fit readings with a real quantity;
    "true"/"false" fit readings whose quantity is unclear and only the
    polarity carries meaning.
    """
    quantity = reading["quantity"]
    polarity = reading["polarity"]
    if state in ("true", "false"):
        if quantity != "unclear":
            return None
        positive = "yes" if state == "true" else "no"
        if polarity == "negative":
            return "no" if positive == "yes" else "yes"
        return positive
    if quantity not in _POSITIVE[state]:
        return None
    effective = state if polarity == "positive" else _COMPLEMENT[state]
    return _POSITIVE[effective][quantity]


def _describe_state(state, question, reference_language) -> str:
    """A sentence about a household, written from the question's own words."""
    label = question.labels.get(reference_language, question.name)
    if state == "some":
        return f'A household where some would answer Yes to "{label}" and others No.'
    if state == "all":
        return f'A household where everyone would answer Yes to "{label}".'
    if state == "none":
        return f'A household where everyone would answer No to "{label}".'
    if state == "true":
        return f'A household where the honest answer to "{label}" is Yes.'
    return f'A household where the honest answer to "{label}" is No.'


def _rules_by_dependent(form) -> dict[str, list[tuple[str, str]]]:
    """Every dependent question's full rule, as (question, code) pieces."""
    rules: dict[str, list[tuple[str, str]]] = {}
    for dependency in form.dependencies:
        rules.setdefault(dependency.dependent, []).extend(
            parse_relevant(dependency.clause) or []
        )
    return rules


def _asked(rules, dependent, question_name, code) -> bool:
    """Is this follow-up asked, given our question's code in one language?

    Clauses about other questions are assumed to be satisfied.
    """
    others: dict[str, str] = {}
    for other, wanted in rules[dependent]:
        if other == question_name:
            if wanted != code:
                return False
        else:
            if other in others and others[other] != wanted:
                return False  # the rule asks the same question for two codes
            others[other] = wanted
    return True


def _follow_ups(form, rules, question_name, codes) -> dict[str, list[str]]:
    dependents: list[str] = []
    for dependency in form.dependencies:
        if dependency.question == question_name and dependency.dependent not in dependents:
            dependents.append(dependency.dependent)
    return {
        language: [
            dependent
            for dependent in dependents
            if _asked(rules, dependent, question_name, codes[language])
        ]
        for language in codes
    }


def _build_household(form, rules, question, answer):
    """Returns (Household, "") or (None, reason)."""
    readings = answer.readings or {}
    missing = [language for language in form.languages if language not in readings]
    if missing:
        return None, "no saved reading for every language"

    for state in _STATE_ORDER:
        answers = {}
        for language in form.languages:
            value = answer_for_state(state, readings[language])
            if value is None:
                break
            answers[language] = value
        else:
            if len(set(answers.values())) > 1:
                asked = _follow_ups(form, rules, question.name, answers)
                return (
                    Household(
                        state,
                        _describe_state(state, question, form.languages[0]),
                        answer.example_household,
                        answers,
                        asked,
                    ),
                    "",
                )

    return None, "the readings never give different answers in a state of facts this module can build"


def _household_from_example(form, rules, question, answer, example_answers):
    """Run the AI's own example household through the real skip rules.

    Returns None when a language's answer is missing or the answers agree
    across languages; those cases are never guessed at.
    """
    codes = {}
    for language in form.languages:
        code = (example_answers or {}).get(language)
        if code not in ("yes", "no"):
            return None
        codes[language] = code
    if len(set(codes.values())) < 2:
        return None

    asked = _follow_ups(form, rules, question.name, codes)
    description = answer.example_household or "the AI's example household"
    description = description.split(". ")[0].rstrip(".")
    description = description[0].upper() + description[1:]
    return Household("example", description, answer.example_household, codes, asked)


def simulate(form, review, answers, only=None, example_resolver=None) -> list[Finding]:
    """Simulate every reviewed yes/no question on the form.

    "review" holds the person's confirmed decisions; "answers" maps a
    question name to its saved meaning-check Answer.  "only" limits the
    simulation to those question names; the rest are left out entirely.

    "example_resolver(question)" may return the AI example household's
    answers per language; they are used when the usual states of facts
    cannot tell the languages apart, e.g. when only the time frame moved.
    """
    rules = _rules_by_dependent(form)
    findings: list[Finding] = []

    for question in form.yes_no_questions:
        if only is not None and question.name not in only:
            continue
        decision = review.get(question.name)
        if decision is None:
            findings.append(
                Finding(question.name, "", "unreviewed", note="not reviewed yet")
            )
            continue

        confirmed = decision.verdict
        if confirmed == "SAME MEANING":
            continue
        if confirmed == "NEEDS A PERSON TO DECIDE":
            findings.append(
                Finding(
                    question.name,
                    confirmed,
                    "needs_person",
                    note="a person has to decide first",
                )
            )
            continue

        # MEANING CHANGED (confirmed)
        dependents = [
            dependency.dependent
            for dependency in form.dependencies
            if dependency.question == question.name
        ]
        if not dependents:
            findings.append(
                Finding(
                    question.name,
                    confirmed,
                    "no_skip",
                    note="meaning changed, nobody skipped",
                )
            )
            continue

        answer = answers.get(question.name)
        if answer is None:
            findings.append(Finding(question.name, confirmed, "unclear", note=UNTESTABLE_NOTE))
            continue

        household = None
        readings = answer.readings or {}
        if all(language in readings for language in form.languages):
            household, _reason = _build_household(form, rules, question, answer)
        if household is None and example_resolver is not None:
            example_answers = example_resolver(question) or {}
            household = _household_from_example(
                form, rules, question, answer, example_answers
            )
        if household is None:
            findings.append(Finding(question.name, confirmed, "unclear", note=UNTESTABLE_NOTE))
            continue

        patterns = {tuple(asked) for asked in household.asked.values()}
        kind = "routing" if len(patterns) > 1 else "same_routing"
        findings.append(Finding(question.name, confirmed, kind, [household]))

    return findings


def simulate_label_flips(form, only=None) -> list[Finding]:
    """Simulate households for questions whose answer labels sit on wrong codes.

    For each code the question's skip rules look for, a household whose true
    answer is that code picks the label that *means* it in each language.
    The code that label is stored as is then run through the real rules.
    Languages the word lists cannot read are noted, never guessed.
    "only" limits the simulation to those question names.
    """
    flips, _ = check_labels(form)
    if not flips:
        return []

    rules = _rules_by_dependent(form)
    affected = {flip.question for flip in flips}
    findings: list[Finding] = []

    for question in form.yes_no_questions:
        if question.name not in affected:
            continue
        if only is not None and question.name not in only:
            continue

        wanted_codes: list[str] = []
        for dependency in form.dependencies:
            if dependency.question != question.name:
                continue
            for _, code in parse_relevant(dependency.clause) or []:
                if code not in wanted_codes:
                    wanted_codes.append(code)

        for wanted in wanted_codes:
            resolved: dict[str, str] = {}
            unresolved: list[str] = []
            for language in form.languages:
                stored = stored_code_meaning(form, question, language, wanted)
                if stored is None:
                    unresolved.append(language)
                else:
                    resolved[language] = stored

            note = ""
            if unresolved:
                note = (
                    f"can't tell which label means '{wanted}' in "
                    f"{', '.join(unresolved)}"
                )

            if not resolved or len(set(resolved.values())) < 2:
                findings.append(
                    Finding(
                        question.name,
                        "answer labels",
                        "label_same_routing",
                        note=note
                        or "labels sit on wrong codes, but the same follow-ups are asked in each language",
                    )
                )
                continue

            asked = _follow_ups(form, rules, question.name, resolved)
            reference = question.labels.get(form.languages[0], question.name)
            description = (
                f'A household whose true answer to "{reference}" is \'{wanted}\'.'
            )
            household = Household(wanted, description, "", resolved, asked)
            findings.append(
                Finding(
                    question.name, "answer labels", "label_routing", [household], note
                )
            )

    return findings
