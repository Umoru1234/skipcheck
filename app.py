"""SkipCheck on one web page.

Start it with:  streamlit run app.py

All the thinking is done by the skipcheck package; this file only draws
the page and passes clicks through to it.
"""

import hashlib
import tempfile
import time
from pathlib import Path

import streamlit as st

from skipcheck.form_reader import read_form
from skipcheck.label_check import check_labels, controlling_questions
from skipcheck.meaning_check import MeaningChecker
from skipcheck.review import ReviewFile, agree_with_pending, fingerprint, review_path_for_upload
from skipcheck.simulation import (
    UNTESTABLE_NOTE,
    problem_total,
    problem_total_text,
    results_breakdown,
    simulate,
    simulate_label_flips,
    unreviewed_text,
)
from simulate_households import label_routing_sentences, routing_sentences

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "gemini_cache.json"

st.set_page_config(page_title="SkipCheck", page_icon="🔎", layout="wide")
st.title("SkipCheck")
st.caption(
    "Checks a translated XLSForm survey for yes/no questions whose "
    "translation changes which households are asked what."
)

# --- upload -------------------------------------------------------------------

uploaded = st.file_uploader("Upload an XLSForm (.xlsx)", type=["xlsx"])

if uploaded is not None:
    content = uploaded.getvalue()
    digest = hashlib.sha256(content).hexdigest()
    if st.session_state.get("form_digest") != digest:
        try:
            folder = Path(tempfile.mkdtemp(prefix="skipcheck_"))
            form_path = folder / uploaded.name
            form_path.write_bytes(content)
            st.session_state.form = read_form(form_path)
            st.session_state.review = ReviewFile(
                review_path_for_upload(uploaded.name, content, ROOT)
            )
            st.session_state.answers = {}
            st.session_state.form_digest = digest
            # a new form starts with everything ticked and boxes closed
            for key in [k for k in st.session_state if k.startswith("check-")]:
                del st.session_state[key]
            st.session_state.pop("show_all", None)
            st.session_state.pop("gemini_unreachable", None)
            st.session_state.pop("last_run_text", None)
        except Exception as error:  # a file that is not a usable XLSForm
            st.session_state.pop("form", None)
            st.error(f"That file could not be read as an XLSForm: {error}")

form = st.session_state.get("form")
if form is None:
    st.info("Upload an XLSForm to begin.")
    st.stop()

# --- what is on the form ------------------------------------------------------

st.header("Yes/no questions that control skip rules")
st.write("Languages on this form: " + ", ".join(form.languages))

reference = form.languages[0]
rows = []
for question in controlling_questions(form):
    controls = []
    for dependency in form.dependencies:
        if dependency.question == question.name and dependency.dependent not in controls:
            controls.append(dependency.dependent)
    rows.append(
        {
            "Question": question.name,
            f"Question ({reference})": question.labels.get(reference, ""),
            "Controls": ", ".join(controls),
        }
    )
st.table(rows)

# --- meaning check ------------------------------------------------------------

st.header("Meaning check")
st.caption(
    "Saved Gemini answers are reused, so questions already checked cost nothing; "
    "only new or edited questions are sent to Gemini."
)

controlling = controlling_questions(form)
controlling_names = {question.name for question in controlling}
for question in controlling:
    st.session_state.setdefault(f"check-{question.name}", True)

if controlling:
    all_ticked = all(
        st.session_state[f"check-{question.name}"] for question in controlling
    )
    select_all = st.checkbox("Select all", value=all_ticked)
    if select_all != all_ticked:
        for question in controlling:
            st.session_state[f"check-{question.name}"] = select_all
        st.rerun()

    for question in controlling:
        st.checkbox(
            f"{question.name} — {question.labels.get(form.languages[0], '')}",
            key=f"check-{question.name}",
        )

ticked = [
    question.name
    for question in controlling
    if st.session_state.get(f"check-{question.name}", True)
]
skipped = [
    question.name for question in controlling if question.name not in ticked
]

if controlling and not ticked:
    st.caption("Tick at least one question to run the check.")

if st.button(
    "Run meaning check", type="primary", disabled=bool(controlling) and not ticked
):
    to_check = [
        question
        for question in form.yes_no_questions
        if question.name not in controlling_names or question.name in ticked
    ]
    pairs = [
        (question, form.choice_lists.get(question.choice_list, {}))
        for question in to_check
    ]
    checker = MeaningChecker(CACHE)
    answers = st.session_state.answers
    progress = st.progress(0.0, text="Starting…")
    started = time.monotonic()
    st.session_state.pop("last_run_text", None)
    finished = [0]
    unreachable = []

    def show_progress(question, answer):
        finished[0] += 1
        progress.progress(
            finished[0] / len(pairs),
            text=f"Checked {question.name} ({finished[0]} of {len(pairs)})…",
        )

    try:
        # Up to three questions are asked at once; rate limits wait and retry.
        results = checker.check_many(pairs, on_result=show_progress)
        answers.update(results)
        asked = sum(1 for answer in results.values() if not answer.from_cache)
        saved = len(results) - asked
        # Older saved answers have no example-household answers.  Ask Gemini
        # again for those few questions now, with the progress bar showing,
        # instead of while the Results section is being drawn.
        needs_examples = [
            (question, options)
            for question, options in pairs
            if (answer := answers.get(question.name)) is not None
            and answer.verdict == "MEANING CHANGED"
            and not answer.example_answers
        ]
        steps = len(pairs) + len(needs_examples)
        for number, (question, options) in enumerate(needs_examples, 1):
            progress.progress(
                (len(pairs) + number - 1) / steps,
                text=(
                    f"Asking Gemini again for {question.name}'s example "
                    f"household ({number} of {len(needs_examples)})…"
                ),
            )
            try:
                refreshed = checker.check(question, options, use_legacy=False)
                if not refreshed.from_cache:
                    # This question was counted as a saved answer a moment ago.
                    if answers[question.name].from_cache:
                        saved -= 1
                    asked += 1
                answers[question.name] = refreshed
            except RuntimeError:
                # Gemini could not be reached.  Keep the old answer; Results
                # shows this question as untestable for now, never crashes.
                unreachable.append(question.name)
        progress.progress(1.0, text="Meaning check finished.")
        elapsed = time.monotonic() - started
        count = len(results)
        word = "question" if count == 1 else "questions"
        st.session_state.last_run_text = (
            f"Checked {count} {word} in {elapsed:.1f} seconds "
            f"({asked} asked Gemini, {saved} from saved answers)."
        )
    except RuntimeError as error:
        progress.empty()
        st.error(str(error))
    st.session_state.gemini_unreachable = unreachable

if st.session_state.get("last_run_text"):
    st.caption(st.session_state.last_run_text)

answers = st.session_state.answers
if not answers:
    st.stop()

# --- review -------------------------------------------------------------------

st.header("Review the AI's verdicts")
st.caption(
    "Agree with the AI, or set the verdict yourself. Decisions are saved in "
    "the form's review file, shared with the terminal screen, so a later "
    "visit only asks about new or changed questions."
)
review = st.session_state.review

if st.button("Agree with all"):
    items = [
        (question, form.choice_lists.get(question.choice_list, {}), answer.verdict)
        for question in form.yes_no_questions
        if (answer := answers.get(question.name)) is not None
    ]
    agree_with_pending(review, items)
    st.rerun()

show_all = st.toggle("Show all questions", value=False, key="show_all")

for question in form.yes_no_questions:
    answer = answers.get(question.name)
    if answer is None:
        continue
    options = form.choice_lists.get(question.choice_list, {})
    mark = fingerprint(question.labels, options, answer.verdict)
    decision = review.get(question.name)
    pending = review.is_pending(question.name, mark)
    status = "needs your review" if pending else decision.verdict

    with st.expander(f"{question.name} — {status}", expanded=pending or show_all):
        st.markdown(f"**AI verdict: {answer.verdict}**")
        for language, reading in answer.readings.items():
            st.markdown(
                f"**{language}:** {reading['who']} · {reading['what']} · "
                f"quantity: {reading['quantity']} · polarity: {reading['polarity']} · "
                f"time frame: {reading['time_frame']}"
            )
            words = "; ".join(
                f"{field}='{value}'"
                for field, value in reading["deciding_words"].items()
                if value
            )
            if words:
                st.caption(f"quoted words: {words}")
        if not answer.readings:
            st.caption(answer.note)
        if answer.example_household:
            st.caption(f"AI's example household: {answer.example_household}")

        if decision is not None:
            how = "you agreed" if decision.agreed else "you changed it"
            note = f" — note: {decision.note}" if decision.note else ""
            st.success(f"Your decision: {decision.verdict} ({how}){note}")

        note_key = f"note-{question.name}"
        st.text_input("Optional short note", key=note_key)

        columns = st.columns(4)
        choices = [
            ("Agree", answer.verdict, True),
            ("Same meaning", "SAME MEANING", False),
            ("Meaning changed", "MEANING CHANGED", False),
            ("Needs a person", "NEEDS A PERSON TO DECIDE", False),
        ]
        for column, (label, verdict, agreed) in zip(columns, choices):
            if column.button(label, key=f"{label}-{question.name}"):
                review.decide(
                    question.name,
                    verdict,
                    st.session_state.get(note_key, ""),
                    agreed,
                    mark,
                )
                review.save()
                st.rerun()

# --- results ------------------------------------------------------------------

st.header("Results")
checked = {
    question.name
    for question in form.yes_no_questions
    if question.name not in controlling_names or question.name in ticked
}
def example_resolver(question):
    """The example household's answers from the saved meaning-check answer.

    Missing example answers were fetched when "Run meaning check" was
    pressed; drawing Results never asks Gemini.
    """
    answer = answers.get(question.name)
    if answer is None:
        return None
    return answer.example_answers or None


findings = simulate(
    form, review, answers, only=checked, example_resolver=example_resolver
)
breakdown = results_breakdown(
    findings, simulate_label_flips(form, only=checked)
)
_, label_notes = check_labels(form)
questions = {question.name: question for question in form.yes_no_questions}
# Only questions that really ended as "check by hand" count as untested;
# a question Gemini couldn't re-ask may still have been tested from its
# readings, or counted as a label problem.
check_by_hand = {
    finding.question
    for finding in breakdown["other"]
    if finding.kind == "unclear" and finding.note == UNTESTABLE_NOTE
}
unreachable = [
    name
    for name in st.session_state.get("gemini_unreachable", [])
    if name in check_by_hand
]

st.subheader(problem_total_text(problem_total(breakdown)))
st.caption(
    "Counts households that get the wrong follow-up question: meaning flips "
    "and Yes/No answer label problems. Changes with nobody skipped, and "
    "questions that need a person, are listed separately below."
)
unreviewed = [finding for finding in findings if finding.kind == "unreviewed"]
if unreviewed:
    st.caption(unreviewed_text(len(unreviewed)))
if skipped:
    word = "question" if len(skipped) == 1 else "questions"
    st.caption(f"Skipped {len(skipped)} {word} (not ticked): {', '.join(skipped)}.")
if unreachable:
    names = ", ".join(unreachable)
    st.caption(
        f"Gemini couldn't be reached when the check ran, so {names} could not "
        "be tested automatically. Pressing Run meaning check again may fix it."
    )

if breakdown["meaning_flips"]:
    st.markdown("#### A household loses a follow-up question (meaning flipped)")
    for finding in breakdown["meaning_flips"]:
        question = questions[finding.question]
        for household in finding.households:
            for sentence in routing_sentences(form, question, household):
                st.markdown(f"- {sentence}")

if breakdown["label_problems"]:
    st.markdown("#### A household loses a follow-up question (Yes/No labels on wrong codes)")
    for finding in breakdown["label_problems"]:
        question = questions[finding.question]
        for household in finding.households:
            for sentence in label_routing_sentences(form, question, household):
                st.markdown(f"- {sentence}")

if breakdown["nobody_skipped"]:
    st.markdown("#### Meaning changed, nobody skipped")
    for finding in breakdown["nobody_skipped"]:
        st.markdown(f"- {finding.question}: meaning changed, nobody skipped.")

if breakdown["needs_person"]:
    st.markdown("#### Needs a person to decide")
    for finding in breakdown["needs_person"]:
        st.markdown(
            f"- {finding.question}: needs a person to decide first; no simulation."
        )

if breakdown["other"] or label_notes:
    with st.expander("Other notes", expanded=bool(unreachable)):
        for finding in breakdown["other"]:
            if finding.kind == "unreviewed":
                st.markdown(f"- {finding.question}: not reviewed yet.")
            elif finding.kind == "unclear":
                st.markdown(f"- {finding.question}: {finding.note}")
            elif finding.note:
                st.markdown(f"- {finding.question}: {finding.note}")
        for note in label_notes:
            st.markdown(
                f"- can't tell — {note.list_name} ({note.language}): {note.reason}"
            )
