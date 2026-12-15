"""Run the meaning check on every yes/no question in an XLSForm.

Usage:  python check_meaning.py samples/sample_household.xlsx
"""

import sys
from pathlib import Path

from skipcheck.form_reader import read_form
from skipcheck.meaning_check import MeaningChecker

CACHE = Path(__file__).resolve().parent / "gemini_cache.json"


def main(argv):
    if len(argv) != 1:
        print("usage: python check_meaning.py <form.xlsx>")
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    form = read_form(Path(argv[0]))
    checker = MeaningChecker(CACHE)

    for question in form.yes_no_questions:
        options = form.choice_lists.get(question.choice_list, {})
        try:
            answer = checker.check(question, options)
        except RuntimeError as error:
            print(f"\nStopped at {question.name}: {error}")
            print("Anything printed above came from the cache and cost no calls.")
            return 1

        source = " (from cache)" if answer.from_cache else ""
        print(f"{question.name} - {answer.verdict}{source}")
        if answer.note:
            print(f"  note: {answer.note}")
        for language, reading in answer.readings.items():
            print(
                f"  {language}: who={reading['who']}; what={reading['what']}; "
                f"quantity={reading['quantity']}; polarity={reading['polarity']}; "
                f"time frame={reading['time_frame']}"
            )
        if answer.verdict == "MEANING CHANGED" and answer.example_household:
            print(f"  example household: {answer.example_household}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
