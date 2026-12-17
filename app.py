"""SkipCheck on one web page.

Start it with:  streamlit run app.py

All the thinking is done by the skipcheck package; this file only draws
the page and passes clicks through to it.  The page walks through four
steps: 1 Upload, 2 Meaning check, 3 Review, 4 Results.
"""

import hashlib
import tempfile
import time
from pathlib import Path

import streamlit as st

from skipcheck.form_reader import read_form
from skipcheck.label_check import check_labels, controlling_questions
from skipcheck.meaning_check import MeaningChecker
from skipcheck.page_style import (
    FAQ,
    footer_html,
    hero_html,
    household_table_html,
    nobody_skipped_card_html,
    page_css,
    problem_card_html,
    step_bar_html,
    summary_cards_html,
    upload_card_html,
    verdict_badge,
)
from skipcheck.review import ReviewFile, agree_with_pending, fingerprint, review_path_for_upload
from skipcheck.simulation import (
    UNTESTABLE_NOTE,
    problem_total,
    results_breakdown,
    simulate,
    simulate_label_flips,
    unreviewed_text,
)

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "gemini_cache.json"
SAMPLE_FORM = ROOT / "samples" / "sample_household.xlsx"

st.set_page_config(page_title="SkipCheck", page_icon="🔎", layout="wide")


def _theme_type():
    """The theme Streamlit is showing the page in: "light", "dark" or None."""
    try:
        theme = st.context.theme
        return theme.get("type") if isinstance(theme, dict) else None
    except Exception:
        return None


st.markdown(f"<style>{page_css(_theme_type())}</style>", unsafe_allow_html=True)

# --- hero at the top ----------------------------------------------------------

st.markdown(hero_html(), unsafe_allow_html=True)


# --- loading a form (upload or the sample) ------------------------------------

def load_form(content: bytes, name: str) -> None:
    """Start fresh on a form: read it, find its review file, go to step 2."""
    folder = Path(tempfile.mkdtemp(prefix="skipcheck_"))
    form_path = folder / name
    form_path.write_bytes(content)
    st.session_state.form = read_form(form_path)
    st.session_state.review = ReviewFile(
        review_path_for_upload(name, content, ROOT)
    )
    st.session_state.answers = {}
    st.session_state.form_digest = hashlib.sha256(content).hexdigest()
    # a new form starts with everything ticked and boxes closed
    for key in [k for k in st.session_state if k.startswith("check-")]:
        del st.session_state[key]
    st.session_state.pop("show_all", None)
    st.session_state.pop("gemini_unreachable", None)
    st.session_state.pop("last_run_text", None)
    st.session_state.step = 2


# --- the step bar and which steps are ready -----------------------------------

form = st.session_state.get("form")
answers = st.session_state.get("answers") or {}
review = st.session_state.get("review")
reviewed_any = (
    form is not None
    and review is not None
    and any(review.get(question.name) is not None for question in form.yes_no_questions)
)
readiness = [
    None,  # 1 Upload is always ready
    None if form is not None else "Upload a form first",
    None if answers else "Run the meaning check first",
    None if (answers and reviewed_any) else "Review the verdicts first",
]
step = int(st.session_state.get("step", 1))
step = max(1, min(step, 4))
while step > 1 and readiness[step - 1] is not None:
    step -= 1
st.session_state.step = step

st.markdown(step_bar_html(step, readiness), unsafe_allow_html=True)

nav_back, nav_next, nav_note = st.columns([1, 1, 5])
if nav_back.button("Back", disabled=step == 1, key="nav-back"):
    st.session_state.step = step - 1
    st.rerun()
next_ready = step < 4 and readiness[step] is None
if nav_next.button("Next", type="primary", disabled=not next_ready, key="nav-next"):
    st.session_state.step = step + 1
    st.rerun()
if step < 4 and not next_ready:
    nav_note.caption(f"Next: {readiness[step]}")

# --- 1. Upload ----------------------------------------------------------------

if step == 1:
    st.header("1. Upload")
    with st.container(key="upload-card"):
        st.markdown(upload_card_html(), unsafe_allow_html=True)
        uploaded = st.file_uploader(
            "Upload an XLSForm (.xlsx)", type=["xlsx"], label_visibility="collapsed"
        )
        if uploaded is not None:
            content = uploaded.getvalue()
            if st.session_state.get("form_digest") != hashlib.sha256(content).hexdigest():
                try:
                    load_form(content, uploaded.name)
                    st.rerun()
                except Exception as error:  # a file that is not a usable XLSForm
                    st.session_state.pop("form", None)
                    st.error(f"That file could not be read as an XLSForm: {error}")
        if st.button("Try the sample form", key="try-sample"):
            try:
                load_form(SAMPLE_FORM.read_bytes(), SAMPLE_FORM.name)
                st.rerun()
            except Exception as error:
                st.error(f"The sample form could not be read: {error}")

    if form is None:
        st.info("Upload an XLSForm to begin, or try the sample form.")
    else:
        st.subheader("Yes/no questions that control skip rules")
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

# --- 2. Meaning check ---------------------------------------------------------


def ticked_questions():
    """Which controlling questions are ticked on step 2 (kept between steps)."""
    controlling = controlling_questions(form)
    names = {question.name for question in controlling}
    ticked = [
        question.name
        for question in controlling
        if st.session_state.get(f"check-{question.name}", True)
    ]
    skipped = [question.name for question in controlling if question.name not in ticked]
    return names, ticked, skipped


if step == 2:
    st.header("2. Meaning check")
    st.caption(
        "Saved Gemini answers are reused, so questions already checked cost nothing; "
        "only new or edited questions are sent to Gemini, all together in one "
        "request (at most 10 questions per request)."
    )

    controlling = controlling_questions(form)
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

    controlling_names, ticked, skipped = ticked_questions()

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

        def show_progress(question, answer):
            finished[0] += 1
            progress.progress(
                finished[0] / len(pairs),
                text=f"Checked {question.name} ({finished[0]} of {len(pairs)})…",
            )

        def show_asking(count, number, total):
            word = "question" if count == 1 else "questions"
            progress.progress(
                finished[0] / len(pairs),
                text=f"Asking Gemini about {count} {word} (request {number} of {total})…",
            )

        # One Gemini request per form (split at 10 questions); saved answers and
        # missing example-household answers are handled inside check_many.
        results = checker.check_many(
            pairs, on_result=show_progress, on_ask=show_asking
        )
        answers.update(results)
        st.session_state.gemini_unreachable = list(checker.unreachable)
        missing = [question.name for question in to_check if question.name not in answers]
        if checker.failure and missing:
            # Gemini could not be reached and some questions have no saved answer.
            progress.empty()
            st.error(checker.failure)
        else:
            progress.progress(1.0, text="Meaning check finished.")
            elapsed = time.monotonic() - started
            count = len(pairs)
            word = "question" if count == 1 else "questions"
            requests_word = "request" if checker.requests_made == 1 else "requests"
            asked = sum(1 for answer in results.values() if not answer.from_cache)
            saved = len(results) - asked
            st.session_state.last_run_text = (
                f"Checked {count} {word} in {elapsed:.1f} seconds "
                f"({checker.requests_made} Gemini {requests_word}: "
                f"{asked} asked Gemini, {saved} from saved answers)."
            )

    if st.session_state.get("last_run_text"):
        st.caption(st.session_state.last_run_text)

# --- 3. Review ----------------------------------------------------------------


if step == 3:
    st.header("3. Review")
    st.caption(
        "Agree with the AI, or set the verdict yourself. Decisions are saved in "
        "the form's review file, shared with the terminal screen, so a later "
        "visit only asks about new or changed questions."
    )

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
            st.markdown(
                '<div class="sc-review-head">'
                f'<span class="sc-qname">{question.name}</span>'
                f"{verdict_badge(answer.verdict)}"
                "</div>",
                unsafe_allow_html=True,
            )
            evidence = []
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
                    evidence.append(f"**{language}:** quoted words: {words}")
            if evidence:
                with st.expander("Show evidence", expanded=False):
                    for line in evidence:
                        st.markdown(line)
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

# --- 4. Results ---------------------------------------------------------------


def problem_cards(form, question_name, household, kind="flip"):
    """A card for every follow-up this household is asked in one language
    and skipped in another.  kind colours the card's left edge: red for a
    meaning flip, orange for a Yes/No label problem."""
    dependents = []
    for dependency in form.dependencies:
        if dependency.question == question_name and dependency.dependent not in dependents:
            dependents.append(dependency.dependent)
    cards = []
    for dependent in dependents:
        asked_in = [
            language
            for language in household.asked
            if dependent in household.asked[language]
        ]
        skipped_in = [
            language
            for language in household.asked
            if dependent not in household.asked[language]
        ]
        if asked_in and skipped_in:
            cards.append(
                problem_card_html(
                    question_name,
                    dependent,
                    asked_in,
                    skipped_in,
                    household.description,
                    kind=kind,
                )
            )
    return cards


if step == 4:
    st.header("4. Results")
    controlling_names, ticked, skipped = ticked_questions()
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

    st.markdown(
        summary_cards_html(
            problem_total(breakdown),
            len(breakdown["nobody_skipped"]),
            len(check_by_hand),
        ),
        unsafe_allow_html=True,
    )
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

    # --- table of example households, one column per language ---------------
    table_rows = []
    for finding in breakdown["meaning_flips"] + breakdown["label_problems"]:
        dependents = []
        for dependency in form.dependencies:
            if (
                dependency.question == finding.question
                and dependency.dependent not in dependents
            ):
                dependents.append(dependency.dependent)
        for household in finding.households:
            for dependent in dependents:
                status = {}
                for language in form.languages:
                    if language not in household.asked:
                        status[language] = "—"
                    elif dependent in household.asked[language]:
                        status[language] = "asked"
                    else:
                        status[language] = "skipped"
                table_rows.append(
                    {
                        "question": finding.question,
                        "household": household.description,
                        "follow_up": dependent,
                        "status": status,
                    }
                )
    if table_rows:
        st.markdown("#### Example households")
        st.markdown(
            household_table_html(form.languages, table_rows),
            unsafe_allow_html=True,
        )

    if breakdown["meaning_flips"]:
        st.markdown("#### A household loses a follow-up question (meaning flipped)")
        for finding in breakdown["meaning_flips"]:
            for household in finding.households:
                for card in problem_cards(
                    form, finding.question, household, kind="flip"
                ):
                    st.markdown(card, unsafe_allow_html=True)

    if breakdown["label_problems"]:
        st.markdown("#### A household loses a follow-up question (Yes/No labels on wrong codes)")
        for finding in breakdown["label_problems"]:
            for household in finding.households:
                for card in problem_cards(
                    form, finding.question, household, kind="label"
                ):
                    st.markdown(card, unsafe_allow_html=True)

    if breakdown["nobody_skipped"]:
        st.markdown("#### Meaning changed, nobody skipped")
        for finding in breakdown["nobody_skipped"]:
            st.markdown(
                nobody_skipped_card_html(finding.question), unsafe_allow_html=True
            )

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

# --- FAQ at the bottom of the page, and a simple footer -----------------------

st.markdown("---")
st.subheader("Frequently asked questions")
for question, answer in FAQ:
    with st.expander(question, expanded=False):
        st.markdown(answer)
st.markdown(footer_html(), unsafe_allow_html=True)
