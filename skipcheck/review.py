"""Remember a person's review of the AI's meaning-check verdicts.

Only the decision logic lives here — no printing, no keyboard input — so a
web page can reuse it later.  The screen that talks to you is
review_questions.py.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

VERDICTS = {"SAME MEANING", "MEANING CHANGED", "NEEDS A PERSON TO DECIDE"}


@dataclass
class Decision:
    """One reviewed question."""

    question: str
    verdict: str
    agreed: bool  # True when the person accepted the AI's verdict as-is
    note: str
    fingerprint: str  # what the person was shown when they decided


def fingerprint(labels, options, ai_verdict) -> str:
    """A fingerprint of everything the person saw when deciding.

    Labels, answer options and the AI verdict all go in, so a question is
    asked about again whenever any of them changes.
    """
    payload = json.dumps(
        {"labels": labels, "options": options, "ai_verdict": ai_verdict},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def review_path(form_path) -> Path:
    """The decisions file sits next to the form: form.review.json."""
    return Path(form_path).with_suffix(".review.json")


class ReviewFile:
    """The saved decisions for one form."""

    def __init__(self, path):
        self.path = Path(path)
        self.decisions: dict[str, Decision] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        data = json.loads(self.path.read_text(encoding="utf-8"))
        for name, record in data.get("questions", {}).items():
            if record.get("verdict") in VERDICTS:
                self.decisions[name] = Decision(
                    name,
                    record["verdict"],
                    bool(record.get("agreed", False)),
                    record.get("note", ""),
                    record.get("fingerprint", ""),
                )

    def save(self) -> None:
        payload = {
            "questions": {
                name: {
                    "verdict": decision.verdict,
                    "agreed": decision.agreed,
                    "note": decision.note,
                    "fingerprint": decision.fingerprint,
                }
                for name, decision in self.decisions.items()
            }
        }
        self.path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def get(self, question_name):
        return self.decisions.get(question_name)

    def decide(
        self,
        question_name: str,
        verdict: str,
        note: str = "",
        agreed: bool = False,
        fingerprint_value: str = "",
    ) -> None:
        if verdict not in VERDICTS:
            raise ValueError(f"not a verdict SkipCheck knows: {verdict!r}")
        self.decisions[question_name] = Decision(
            question_name, verdict, agreed, note, fingerprint_value
        )

    def is_pending(self, question_name: str, fingerprint_value: str) -> bool:
        """A question needs review when it is new or what it shows has changed."""
        decision = self.decisions.get(question_name)
        return decision is None or decision.fingerprint != fingerprint_value
