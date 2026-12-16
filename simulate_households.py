"""Simulate example households through the form's skip rules and report problems.

Usage:  python simulate_households.py samples/sample_household.xlsx

Uses your confirmed review decisions (form.review.json) and the saved
meaning-check answers; no new Gemini calls are made.
"""

import sys
from pathlib import Path

from skipcheck.form_reader import read_form
from skipcheck.label_check import check_labels
from skipcheck.meaning_check import MeaningChecker
from skipcheck.review import ReviewFile, review_path
from skipcheck.simulation import simulate, simulate_label_flips

CACHE = Path(__file__).resolve().parent / "gemini_cache.json"


def _answer_word(form, question, language, code) -> str:
    options = form.choice_lists.get(question.choice_list, {})
    return options.get(code, {}).get(language, code)


def routing_sentences(form, question, household) -> list[str]:
    dependents: list[str] = []
    for dependency in form.dependencies:
        if dependency.question == question.name and dependency.dependent not in dependents:
            dependents.append(dependency.dependent)

    if household.example:
        # Prefer the AI's own example household, in its first sentence.
        description = household.example.split(". ")[0].rstrip(".")
    else:
        description = household.description.rstrip(".")
    sentences = []
    for dependent in dependents:
        asked_in = [lang for lang in form.languages if dependent in household.asked[lang]]
        skipped_in = [lang for lang in form.languages if dependent not in household.asked[lang]]
        if asked_in and skipped_in:
            sentences.append(
                f"{description} is asked {dependent} in {', '.join(asked_in)} "
                f"but skips it in {', '.join(skipped_in)}."
            )
    return sentences


def label_routing_sentences(form, question, household) -> list[str]:
    """Plain sentences about a label-flip household, in the readable languages."""
    dependents: list[str] = []
    for dependency in form.dependencies:
        if dependency.question == question.name and dependency.dependent not in dependents:
            dependents.append(dependency.dependent)

    description = household.description.rstrip(".")
    languages = list(household.codes.keys())
    sentences = []
    for dependent in dependents:
        asked_in = [lang for lang in languages if dependent in household.asked[lang]]
        skipped_in = [lang for lang in languages if dependent not in household.asked[lang]]
        if asked_in and skipped_in:
            sentences.append(
                f"{description} is asked {dependent} in {', '.join(asked_in)} "
                f"but skips it in {', '.join(skipped_in)}."
            )
    return sentences


def label_report_lines(form, label_findings, notes) -> list[str]:
    """The Yes/No answer label section of the report."""
    questions = {question.name: question for question in form.yes_no_questions}
    lines = ["", "Yes/No answer labels:"]
    if not label_findings and not notes:
        lines.append("  nothing flagged")
        return lines

    for finding in label_findings:
        question = questions[finding.question]
        lines.append(f"  {finding.question} - answer labels sit on wrong codes")
        for household in finding.households:
            lines.append(f"    {household.description}")
            for language, stored in household.codes.items():
                label = (
                    form.choice_lists.get(question.choice_list, {})
                    .get(stored, {})
                    .get(language, stored)
                )
                asked = household.asked.get(language, [])
                got = f"asked {', '.join(asked)}" if asked else "skips every follow-up"
                lines.append(f"    {language}: picks '{label}', stored as '{stored}', {got}")
            for sentence in label_routing_sentences(form, question, household):
                lines.append(f"    PROBLEM: {sentence}")
        if finding.note:
            lines.append(f"    note: {finding.note}")
        elif finding.kind == "label_same_routing":
            lines.append(f"    {finding.note}")
        lines.append("")

    for note in notes:
        lines.append(f"  can't tell - {note.list_name} ({note.language}): {note.reason}")
    return lines


def report_lines(form, findings) -> list[str]:
    """Turn the simulation findings into plain words."""
    questions = {question.name: question for question in form.yes_no_questions}
    lines: list[str] = []

    for finding in findings:
        question = questions[finding.question]

        if finding.kind == "routing":
            lines.append(f"{finding.question} - MEANING CHANGED (you confirmed this)")
            for household in finding.households:
                lines.append(f"  {household.description}")
                if household.example:
                    lines.append(f"  AI's example: {household.example}")
                for language in form.languages:
                    code = household.codes[language]
                    word = _answer_word(form, question, language, code)
                    asked = household.asked[language]
                    got = f"asked {', '.join(asked)}" if asked else "skips every follow-up"
                    lines.append(f"  {language}: answers {word} (code '{code}'), {got}")
                for sentence in routing_sentences(form, question, household):
                    lines.append(f"  PROBLEM: {sentence}")
            lines.append("")
        elif finding.kind == "same_routing":
            lines.append(
                f"{finding.question} - answers differ between languages, "
                "but the same follow-ups are asked in each"
            )
            lines.append("")
        elif finding.kind == "no_skip":
            lines.append(f"{finding.question} - meaning changed, nobody skipped")
            lines.append("")
        elif finding.kind == "needs_person":
            lines.append(
                f"{finding.question} - needs a person to decide first; no simulation"
            )
            lines.append("")
        elif finding.kind == "unclear":
            lines.append(f"{finding.question} - {finding.note}")
            lines.append("")
        elif finding.kind == "unreviewed":
            lines.append(
                f"{finding.question} - not reviewed yet; run review_questions.py first"
            )
            lines.append("")

    problems = sum(1 for finding in findings if finding.kind == "routing")
    lines.append(f"Problems where a household skips a follow-up: {problems}")
    return lines


def main(argv):
    if len(argv) != 1:
        print("usage: python simulate_households.py <form.xlsx>")
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    form = read_form(Path(argv[0]))
    review = ReviewFile(review_path(argv[0]))
    checker = MeaningChecker(CACHE)

    answers = {}
    for question in form.yes_no_questions:
        options = form.choice_lists.get(question.choice_list, {})
        try:
            answers[question.name] = checker.check(question, options)
        except RuntimeError as error:
            print(f"Stopped at {question.name}: {error}")
            return 1

    def example_resolver(question):
        """The example household's answers, asking Gemini again for this one
        question only when an older saved answer has none."""
        answer = answers.get(question.name)
        if answer is None:
            return None
        if not answer.example_answers:
            options = form.choice_lists.get(question.choice_list, {})
            try:
                answer = checker.check(question, options, use_legacy=False)
            except RuntimeError:
                return None
            answers[question.name] = answer
        return answer.example_answers or None

    findings = simulate(form, review, answers, example_resolver=example_resolver)
    for line in report_lines(form, findings):
        print(line)

    _, notes = check_labels(form)
    for line in label_report_lines(form, simulate_label_flips(form), notes):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
