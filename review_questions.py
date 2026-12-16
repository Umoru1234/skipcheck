"""Review the AI's meaning-check verdicts and record your decisions.

Usage:  python review_questions.py samples/sample_household.xlsx
        python review_questions.py samples/sample_household.xlsx --redo missed_meal

Only questions that are new, or whose labels, answer options or AI verdict
changed since you last decided, are shown.  --redo asks about one question
again by name, even if it was already decided.
"""

import argparse
import sys
from pathlib import Path

from skipcheck.form_reader import read_form
from skipcheck.meaning_check import MeaningChecker
from skipcheck.review import ReviewFile, fingerprint, review_path

CACHE = Path(__file__).resolve().parent / "gemini_cache.json"

CHANGES = {
    "s": "SAME MEANING",
    "c": "MEANING CHANGED",
    "p": "NEEDS A PERSON TO DECIDE",
}


def show(question, answer) -> None:
    print(question.name)
    for language, label in question.labels.items():
        print(f"  {language} question: {label}")
    if not answer.readings:
        print(f"  note: {answer.note}")
    for language, reading in answer.readings.items():
        print(
            f"  {language} reading: who={reading['who']}; what={reading['what']}; "
            f"quantity={reading['quantity']}; polarity={reading['polarity']}; "
            f"time frame={reading['time_frame']}"
        )
        words = "; ".join(
            f"{field}='{value}'"
            for field, value in reading["deciding_words"].items()
            if value
        )
        if words:
            print(f"    deciding words: {words}")
    if answer.example_household:
        print(f"  example household: {answer.example_household}")
    print(f"  AI verdict: {answer.verdict}")


def ask():
    """Returns (agreed, chosen verdict, note).  Raises EOFError if input closes."""
    while True:
        reply = input(
            "Press Enter to agree, or s / c / p to change "
            "(same / changed / person): "
        ).strip().lower()
        if reply == "":
            return True, None, ""
        if reply in CHANGES:
            note = input("Optional short note (Enter to skip): ").strip()
            return False, CHANGES[reply], note


def main(argv):
    parser = argparse.ArgumentParser(
        description="Review the AI's meaning-check verdicts and record your decisions."
    )
    parser.add_argument("form", help="path to the .xlsx form")
    parser.add_argument(
        "--redo",
        action="append",
        default=[],
        metavar="QUESTION",
        help="ask about this question again, even if already decided",
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    form = read_form(Path(args.form))
    checker = MeaningChecker(CACHE)
    review = ReviewFile(review_path(args.form))

    known_names = {question.name for question in form.yes_no_questions}
    unknown = [name for name in args.redo if name not in known_names]
    if unknown:
        for name in unknown:
            print(f"--redo: {name} is not a yes/no question on this form")
        return 2
    redo = set(args.redo)

    asked = 0
    for question in form.yes_no_questions:
        options = form.choice_lists.get(question.choice_list, {})
        answer = checker.check(question, options)
        mark = fingerprint(question.labels, options, answer.verdict)
        if question.name not in redo and not review.is_pending(question.name, mark):
            continue

        asked += 1
        show(question, answer)
        try:
            agreed, chosen, note = ask()
        except EOFError:
            print("\nInput closed, so the review stops here.")
            print("Decisions made so far are saved; run it again to continue.")
            break

        verdict = answer.verdict if agreed else chosen
        review.decide(question.name, verdict, note, agreed, mark)
        review.save()
        print(f"  recorded: {verdict}" + (f"  (note: {note})" if note else ""))
        print()

    print("Decisions on file:")
    if review.decisions:
        for name, decision in review.decisions.items():
            print(f"  {name} - {decision.verdict}")
    else:
        print("  none yet")
    if asked == 0:
        print("Nothing new to review.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
