"""Read an XLSForm spreadsheet and find yes/no questions that control follow-ups.

An XLSForm is an Excel file with a "survey" sheet (one row per question) and a
"choices" sheet (one row per answer option).  A question can have a "relevant"
rule that says when it is asked, such as ``${missed_meal} = 'yes'``.

This module only understands rules made of ``${question} = 'code'`` pieces
joined by "and".  Anything else is reported in ``Form.unreadable_rules``
rather than guessed at.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

LABEL_PREFIX = "label::"

# One piece of a rule, e.g. ${missed_meal} = 'yes'
_CLAUSE = re.compile(r"^\$\{([A-Za-z0-9_\-]+)\}\s*=\s*'([^']*)'$")


@dataclass
class Question:
    """One row of the survey sheet."""

    name: str
    qtype: str
    labels: dict[str, str]  # language -> label text
    relevant: str
    position: int  # row order in the survey sheet
    choice_list: str  # answer list name for select_one questions, else ""


@dataclass
class Dependency:
    """A follow-up question and the rule piece that depends on another question."""

    question: str  # the question being checked, e.g. missed_meal
    dependent: str  # the follow-up it controls, e.g. meal_days
    clause: str  # e.g. ${missed_meal} = 'yes'


@dataclass
class Form:
    """What SkipCheck could read from one form."""

    languages: list[str]
    yes_no_questions: list[Question]
    dependencies: list[Dependency]
    unreadable_rules: list[tuple[str, str]]  # (question name, rule text)
    choice_lists: dict[str, dict[str, dict[str, str]]]  # list name -> code -> language -> label
    question_count: int = 0  # every question on the survey sheet


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _read_sheet(worksheet) -> tuple[list[str], list[dict]]:
    """Return the header row and the non-empty data rows as dictionaries."""
    rows = [list(row) for row in worksheet.iter_rows(values_only=True)]
    if not rows:
        return [], []
    header = [_text(cell) for cell in rows[0]]
    records = []
    for row in rows[1:]:
        if all(_text(cell) == "" for cell in row):
            continue
        record = {}
        for index, column in enumerate(header):
            record[column] = row[index] if index < len(row) else None
        records.append(record)
    return header, records


def parse_relevant(rule: str):
    """Split a relevant rule into (question, code) pairs.

    Returns [] for an empty rule, the pairs for a rule this module understands,
    and None when any part of the rule is not understood.
    """
    text = _text(rule)
    if not text:
        return []
    pairs = []
    for part in re.split(r"\s+and\s+", text, flags=re.IGNORECASE):
        match = _CLAUSE.match(part.strip())
        if match is None:
            return None
        pairs.append((match.group(1), match.group(2)))
    return pairs


def _choice_list(qtype: str):
    """Return the list name of a select_one question, else None."""
    parts = qtype.split()
    if len(parts) >= 2 and parts[0] == "select_one":
        return parts[1]
    return None


def read_form(path) -> Form:
    """Read the survey and choices sheets of an XLSForm file."""
    workbook = load_workbook(Path(path), read_only=True, data_only=True)
    try:
        if "survey" not in workbook.sheetnames or "choices" not in workbook.sheetnames:
            raise ValueError("the workbook needs a 'survey' sheet and a 'choices' sheet")
        survey_header, survey_rows = _read_sheet(workbook["survey"])
        _, choice_rows = _read_sheet(workbook["choices"])
    finally:
        workbook.close()

    languages = [
        column.split(LABEL_PREFIX, 1)[1].strip()
        for column in survey_header
        if column.startswith(LABEL_PREFIX)
    ]

    choice_lists: dict[str, dict[str, dict[str, str]]] = {}
    for record in choice_rows:
        list_name = _text(record.get("list_name"))
        code = _text(record.get("name"))
        if list_name and code:
            labels = {
                language: _text(record.get(f"{LABEL_PREFIX}{language}"))
                for language in languages
            }
            choice_lists.setdefault(list_name, {})[code] = labels

    questions = []
    for position, record in enumerate(survey_rows):
        name = _text(record.get("name"))
        qtype = _text(record.get("type"))
        if not name or not qtype:
            continue
        labels = {
            language: _text(record.get(f"{LABEL_PREFIX}{language}"))
            for language in languages
        }
        questions.append(
            Question(
                name,
                qtype,
                labels,
                _text(record.get("relevant")),
                position,
                _choice_list(qtype) or "",
            )
        )

    yes_no_questions = [
        question
        for question in questions
        if question.choice_list
        and {"yes", "no"} <= set(choice_lists.get(question.choice_list, {}))
    ]

    by_name = {question.name: question for question in questions}
    dependencies: list[Dependency] = []
    unreadable_rules: list[tuple[str, str]] = []
    for question in questions:
        if not question.relevant:
            continue
        pairs = parse_relevant(question.relevant)
        if pairs is None or any(name not in by_name for name, _ in pairs):
            unreadable_rules.append((question.name, question.relevant))
            continue
        for name, code in pairs:
            if by_name[name].position < question.position:
                dependencies.append(
                    Dependency(name, question.name, f"${{{name}}} = '{code}'")
                )

    return Form(
        languages,
        yes_no_questions,
        dependencies,
        unreadable_rules,
        choice_lists,
        len(questions),
    )
