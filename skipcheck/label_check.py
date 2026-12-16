"""Check that answer labels sit on the right stored codes.

Pure logic, no screen and no AI.  For every choice list used by a yes/no
question that controls a skip rule, each answer label is compared with a
small built-in word list of yes / no / don't-know words in common
languages.  A label that means something other than its stored code is
flagged.  Unknown languages and unrecognized labels get "can't tell"
rather than a guess.
"""

import re
import unicodedata
from dataclasses import dataclass

# Words that mean yes, no and don't know, keyed by the short language code
# found in label column names like "French (fr)".
WORDS = {
    "en": {
        "yes": {"yes", "yeah"},
        "no": {"no", "nope"},
        "dk": {"don't know", "not sure", "no idea"},
    },
    "fr": {
        "yes": {"oui"},
        "no": {"non"},
        "dk": {"ne sait pas", "je ne sais pas", "ne connaît pas"},
    },
    "es": {
        "yes": {"sí", "si"},
        "no": {"no"},
        "dk": {"no sabe", "no lo sabe", "ns/nc"},
    },
    "pt": {
        "yes": {"sim"},
        "no": {"não", "nao"},
        "dk": {"não sabe", "nao sabe", "não sei"},
    },
    "de": {
        "yes": {"ja"},
        "no": {"nein"},
        "dk": {"weiß nicht", "weiss nicht", "keine angabe"},
    },
    "it": {
        "yes": {"sì", "si"},
        "no": {"no"},
        "dk": {"non so", "non lo so"},
    },
    "ar": {
        "yes": {"نعم"},
        "no": {"لا"},
        "dk": {"لا أعرف", "لا أدري"},
    },
    "sw": {
        "yes": {"ndiyo"},
        "no": {"hapana", "siyo"},
        "dk": {"sijui", "haijulikani"},
    },
}


@dataclass
class LabelFlip:
    """A label that means something other than the code it is stored as."""

    question: str
    list_name: str
    language: str
    label: str
    means: str  # "yes", "no" or "dk": what the label means
    stored_as: str


@dataclass
class LabelNote:
    """Something the checker could not tell and did not guess about."""

    list_name: str
    language: str
    reason: str


def _normal(text) -> str:
    """Lowercase, strip accents and punctuation, so "Sí" and "OUI" match."""
    text = unicodedata.normalize("NFD", text or "")
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = text.lower()
    text = re.sub(r"['’]", "", text)
    text = re.sub(r"[^a-z0-9؀-ۿ ]", " ", text)
    return " ".join(text.split())


def language_code(language_name) -> str:
    """The short code in a label column name: "French (fr)" -> "fr"."""
    match = re.search(r"\(([^()]+)\)\s*$", language_name or "")
    return match.group(1).strip().lower() if match else ""


def meaning_of(label, words):
    """What a label means ("yes", "no", "dk"), or None if unrecognized."""
    normalized = _normal(label)
    if not normalized:
        return None
    for meaning, word_set in words.items():
        if normalized in {_normal(word) for word in word_set}:
            return meaning
    return None


def controlling_questions(form):
    """The yes/no questions that have at least one follow-up depending on them."""
    controlling = {dependency.question for dependency in form.dependencies}
    return [
        question
        for question in form.yes_no_questions
        if question.name in controlling
    ]


def check_labels(form):
    """Returns (flips, notes) for every controlling question's choice list."""
    flips: list[LabelFlip] = []
    notes: list[LabelNote] = []
    seen_notes = set()

    for question in controlling_questions(form):
        options = form.choice_lists.get(question.choice_list, {})
        if not options:
            continue
        for language in form.languages:
            words = WORDS.get(language_code(language))
            if words is None:
                key = (question.choice_list, language, "no word list")
                if key not in seen_notes:
                    seen_notes.add(key)
                    notes.append(
                        LabelNote(
                            question.choice_list,
                            language,
                            "no word list for this language, so I can't tell",
                        )
                    )
                continue
            for stored, labels in options.items():
                label = labels.get(language, "")
                meaning = meaning_of(label, words)
                if meaning is None:
                    if _normal(label):
                        reason = (
                            f"the label '{label}' on code '{stored}' is not a "
                            "word I know, so I can't tell"
                        )
                        key = (question.choice_list, language, reason)
                        if key not in seen_notes:
                            seen_notes.add(key)
                            notes.append(
                                LabelNote(question.choice_list, language, reason)
                            )
                elif meaning != stored:
                    flips.append(
                        LabelFlip(
                            question.name,
                            question.choice_list,
                            language,
                            label,
                            meaning,
                            stored,
                        )
                    )
    return flips, notes


def stored_code_meaning(form, question, language, meaning):
    """The code whose label in this language means `meaning`, or None.

    None when the language has no word list, or when zero or several codes
    carry a label with that meaning.
    """
    options = form.choice_lists.get(question.choice_list, {})
    words = WORDS.get(language_code(language))
    if not words:
        return None
    matches = [
        code
        for code, labels in options.items()
        if meaning_of(labels.get(language, ""), words) == meaning
    ]
    if len(matches) == 1:
        return matches[0]
    return None
