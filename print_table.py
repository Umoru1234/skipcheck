"""Print the yes/no questions in an XLSForm and the follow-ups they control.

Usage:  python print_table.py samples/sample_household.xlsx
"""

import sys
from pathlib import Path

from skipcheck.form_reader import read_form


def _print_table(header, rows):
    widths = [
        max(len(str(row[index])) for row in [header] + rows)
        for index in range(len(header))
    ]

    def line(cells):
        return " | ".join(str(cell).ljust(widths[index]) for index, cell in enumerate(cells))

    print(line(header))
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(line(row))


def main(argv):
    if len(argv) != 1:
        print("usage: python print_table.py <form.xlsx>")
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    form = read_form(Path(argv[0]))

    rows = []
    for question in form.yes_no_questions:
        controls: list[str] = []
        clauses: list[str] = []
        for dependency in form.dependencies:
            if dependency.question != question.name:
                continue
            if dependency.dependent not in controls:
                controls.append(dependency.dependent)
            if dependency.clause not in clauses:
                clauses.append(dependency.clause)
        rows.append(
            [question.name]
            + [question.labels.get(language, "") for language in form.languages]
            + [", ".join(controls), " and ".join(clauses)]
        )

    header = ["question"] + form.languages + ["controls", "rule"]
    _print_table(header, rows)

    if form.unreadable_rules:
        print("\nRules I couldn't read:")
        for name, rule in form.unreadable_rules:
            print(f"  {name}: {rule}")
    else:
        print("\nRules I couldn't read: none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
