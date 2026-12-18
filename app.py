"""SkipCheck on one web page.

Start it with:  streamlit run app.py

All the thinking is done by the skipcheck package; this file only draws
the page and passes clicks through to it.  The page walks through five
steps: 1 Load form, 2 Check meaning, 3 Run households, 4 Yes/No labels,
5 Fix wording (test a corrected wording or label without changing the
uploaded file).  Every heading, column and banner takes its language
names from the uploaded form.
"""

import hashlib
import html
import tempfile
import time
from pathlib import Path

import streamlit as st

from skipcheck.fixing import fix_label, fix_meaning
from skipcheck.form_reader import read_form
from skipcheck.label_check import (
    WORDS,
    check_labels,
    controlling_questions,
    language_code,
    meaning_of,
)
from skipcheck.meaning_check import MeaningChecker, requests_left
from skipcheck.page_style import (
    DRAG_SCRIPT,
    FAQ,
    banner_html,
    confirmed_badge_html,
    file_card_html,
    fix_result_html,
    footer_html,
    households_table_html,
    labels_table_html,
    low_requests_text,
    misrouted_banner_text,
    number_cards_html,
    page_css,
    readings_table_html,
    requests_left_text,
    summary_line_html,
    top_bar_html,
    verdict_words,
    upload_box_html,
    verdict_badge,
)
from skipcheck.review import ReviewFile, agree_with_pending, fingerprint, review_path_for_upload
from skipcheck.simulation import (
    UNTESTABLE_NOTE,
    results_breakdown,
    simulate,
    simulate_label_flips,
    unreviewed_text,
)

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "gemini_cache.json"
SAMPLE_FORM = ROOT / "samples" / "sample_household.xlsx"

st.set_page_config(page_title="SkipCheck", page_icon="🔎", layout="wide")


# Light mode first, like the design; the sun/moon switch in the top bar
# changes only the colours, so the step, answers and review decisions stay.
st.session_state.setdefault("theme", "light")
theme = st.session_state.theme if st.session_state.theme in ("light", "dark") else "light"
st.markdown(f"<style>{page_css(theme)}</style>", unsafe_allow_html=True)


# --- loading a form (upload or the sample) ------------------------------------

def load_form(content: bytes, name: str) -> None:
    """Start fresh on a form: read it, find its review file, go to step 2."""
    folder = Path(tempfile.mkdtemp(prefix="skipcheck_"))
    form_path = folder / name
    form_path.write_bytes(content)
    st.session_state.form = read_form(form_path)
    st.session_state.form_name = name
    st.session_state.review = ReviewFile(
        review_path_for_upload(name, content, ROOT)
    )
    st.session_state.answers = {}
    st.session_state.form_digest = hashlib.sha256(content).hexdigest()
    # a new form starts with everything ticked and boxes closed
    for key in [
        k
        for k in st.session_state
        if k.startswith("check-") or k.startswith("fix-")
    ]:
        del st.session_state[key]
    st.session_state.pop("show_all", None)
    st.session_state.pop("gemini_unreachable", None)
    st.session_state.pop("last_run_text", None)
    st.session_state.pop("fix_results", None)
    st.session_state.pop("fix_error", None)
    st.session_state.step = 2


# --- the top bar and which steps are ready ------------------------------------

form = st.session_state.get("form")
answers = st.session_state.get("answers") or {}
review = st.session_state.get("review")
reviewed_any = (
    form is not None
    and review is not None
    and any(review.get(question.name) is not None for question in form.yes_no_questions)
)
if form is None:
    step3_reason = "Load a form first"
elif not answers:
    step3_reason = "Check the meaning first"
elif not reviewed_any:
    step3_reason = "Confirm the readings first"
else:
    step3_reason = None
readiness = [
    None,  # 1 Load form is always ready
    None if form is not None else "Load a form first",
    step3_reason,
    None if form is not None else "Load a form first",
    None if form is not None else "Load a form first",
]
LAST_STEP = len(readiness)
step = int(st.session_state.get("step", 1))
step = max(1, min(step, LAST_STEP))
while step > 1 and readiness[step - 1] is not None:
    step -= 1
st.session_state.step = step

with st.container(key="topbar"):
    brand_col, theme_col = st.columns([9, 1], vertical_alignment="center")
    brand_col.markdown(top_bar_html(step, readiness), unsafe_allow_html=True)
    if theme_col.button(
        "🌙" if theme == "light" else "☀️",
        key="theme-toggle",
        help="Switch between light and dark mode",
    ):
        st.session_state.theme = "dark" if theme == "light" else "light"
        st.rerun()

nav_back, nav_next, _nav_spacer = st.columns([1, 1, 8])
if nav_back.button("Back", disabled=step == 1, key="nav-back"):
    st.session_state.step = step - 1
    st.rerun()
next_reason = readiness[step] if step < LAST_STEP else None
next_ready = step < LAST_STEP and next_reason is None
# The reason a step is locked is shown as a tooltip on the Next button only.
if nav_next.button(
    "Next",
    type="primary",
    disabled=not next_ready,
    key="nav-next",
    help=next_reason if (step < LAST_STEP and next_reason is not None) else None,
):
    st.session_state.step = step + 1
    st.rerun()

# A small line near the top: about how many Gemini requests are left today.
requests_today_left = requests_left()
st.markdown(
    f'<div class="sc-requests-line">'
    f"{html.escape(requests_left_text(requests_today_left))}</div>",
    unsafe_allow_html=True,
)


# --- shared helpers -----------------------------------------------------------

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


def checked_questions():
    """The yes/no questions the simulation runs on (ticked ones only)."""
    controlling_names, ticked, skipped = ticked_questions()
    checked = {
        question.name
        for question in form.yes_no_questions
        if question.name not in controlling_names or question.name in ticked
    }
    return checked, ticked, skipped


def example_resolver(question):
    """The example household's answers from the saved meaning-check answer.

    Missing example answers were fetched when "Run meaning check" was
    pressed; drawing Results never asks Gemini.
    """
    answer = answers.get(question.name)
    if answer is None:
        return None
    return answer.example_answers or None


def run_simulation():
    """Simulate the confirmed verdicts; returns (findings, breakdown)."""
    checked, _ticked, _skipped = checked_questions()
    findings = simulate(
        form, review, answers, only=checked, example_resolver=example_resolver
    )
    breakdown = results_breakdown(
        findings, simulate_label_flips(form, only=checked)
    )
    return findings, breakdown


def all_reviewed():
    """True once every answered question has a confirmed decision."""
    answered = [
        question
        for question in form.yes_no_questions
        if answers.get(question.name) is not None
    ]
    if not answered:
        return False
    for question in answered:
        options = form.choice_lists.get(question.choice_list, {})
        mark = fingerprint(question.labels, options, answers[question.name].verdict)
        if review.get(question.name) is None or review.is_pending(question.name, mark):
            return False
    return True


def step_subtitle(step_number):
    languages = form.languages if form is not None else []
    if step_number == 1:
        if len(languages) >= 2:
            names = ", ".join(languages[:-1]) + " and " + languages[-1]
            return f"An XLSForm with {names} labels. The skip rules are shared."
        if languages:
            return f"An XLSForm with {languages[0]} labels. The skip rules are shared."
        return "An XLSForm with one label column per language. The skip rules are shared."
    if step_number == 2:
        return "The AI states each reading and quotes the exact words it relied on. You confirm."
    if step_number == 3:
        return "Example households run through the form's real skip rules, language by language."
    if step_number == 4:
        return "Each Yes/No label is checked against what the word really means in its language."
    return "You change the text. The app checks the meaning and re-runs the households. Your file is never changed."


def step_heading(title):
    st.header(title)
    st.markdown(
        f'<p class="sc-step-sub">{step_subtitle(st.session_state.step)}</p>',
        unsafe_allow_html=True,
    )


# --- 1. Load form -------------------------------------------------------------

if step == 1:
    with st.container(key="step-content-1"):
        step_heading("Load your survey form")
        if form is None:
            with st.container(key="upload-card"):
                st.markdown(upload_box_html(), unsafe_allow_html=True)
                uploaded = st.file_uploader(
                    "Upload an XLSForm (.xlsx)",
                    type=["xlsx"],
                    label_visibility="collapsed",
                    key="form-upload",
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
                st.iframe(DRAG_SCRIPT, height=1)
            sample_left, sample_mid, sample_right = st.columns([2, 1.5, 2])
            if sample_mid.button("Try the sample form", key="try-sample", icon="✨"):
                try:
                    load_form(SAMPLE_FORM.read_bytes(), SAMPLE_FORM.name)
                    st.rerun()
                except Exception as error:
                    st.error(f"The sample form could not be read: {error}")
        else:
            name = st.session_state.get("form_name", "form.xlsx")
            subtitle = (
                "Sample form · fictional"
                if name == SAMPLE_FORM.name
                else "XLSForm · loaded from your computer"
            )
            st.markdown(file_card_html(name, subtitle), unsafe_allow_html=True)
            deciding = len(controlling_questions(form))
            st.markdown(
                number_cards_html(
                    [
                        (form.question_count, "questions"),
                        (len(form.languages), "languages: " + ", ".join(form.languages)),
                        (deciding, "yes/no questions decide a skip"),
                    ]
                ),
                unsafe_allow_html=True,
            )
            with st.expander("Questions that control skip rules", expanded=False):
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
            with st.expander("Load a different form", expanded=False):
                uploaded = st.file_uploader(
                    "Upload an XLSForm (.xlsx)", type=["xlsx"], key="replace-upload"
                )
                if uploaded is not None:
                    try:
                        load_form(uploaded.getvalue(), uploaded.name)
                        st.rerun()
                    except Exception as error:
                        st.error(f"That file could not be read as an XLSForm: {error}")

# --- 2. Check meaning ---------------------------------------------------------

if step == 2:
    with st.container(key="step-content-2"):
        step_heading("What does each language actually ask?")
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
        if requests_today_left <= 3:
            st.warning(low_requests_text(requests_today_left))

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

            def show_busy(_try, _wait):
                progress.progress(
                    finished[0] / len(pairs),
                    text="Gemini is busy, trying again...",
                )

            # One Gemini request per form (split at 10 questions); saved answers are
            # never re-asked and missing example-household answers are handled there.
            results = checker.check_many(
                pairs, on_result=show_progress, on_ask=show_asking, on_busy=show_busy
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
                # Redraw so the top bar, Next button and table use the new answers.
                st.rerun()

        if st.session_state.get("last_run_text"):
            st.caption(st.session_state.last_run_text)

        if answers:
            rows = []
            for question in form.yes_no_questions:
                answer = answers.get(question.name)
                if answer is None:
                    continue
                cells = {}
                for language in form.languages:
                    reading = answer.readings.get(language)
                    if reading is None:
                        cells[language] = {"note": answer.note or "no reading"}
                        continue
                    words = "; ".join(
                        f"{field}='{value}'"
                        for field, value in reading.get("deciding_words", {}).items()
                        if value
                    )
                    cells[language] = {
                        "reading": (
                            f"{reading.get('who', '')}: {reading.get('what', '')} — "
                            f"{reading.get('quantity', '')}, {reading.get('polarity', '')}, "
                            f"time frame: {reading.get('time_frame', '')}"
                        ),
                        "quote": words,
                    }
                rows.append(
                    {
                        "question": question.name,
                        "cells": cells,
                        "verdict": answer.verdict,
                        "flipped": answer.verdict == "MEANING CHANGED",
                    }
                )
            st.markdown(
                readings_table_html(form.languages, rows), unsafe_allow_html=True
            )

            confirm_left, confirm_right = st.columns([5, 1.6])
            if all_reviewed():
                confirm_right.markdown(confirmed_badge_html(), unsafe_allow_html=True)
            elif confirm_right.button("Confirm", type="primary", key="confirm-readings"):
                items = [
                    (question, form.choice_lists.get(question.choice_list, {}), answer.verdict)
                    for question in form.yes_no_questions
                    if (answer := answers.get(question.name)) is not None
                ]
                agree_with_pending(review, items)
                st.rerun()

            if st.toggle("Change a verdict", value=False, key="show_review"):
                for question in form.yes_no_questions:
                    answer = answers.get(question.name)
                    if answer is None:
                        continue
                    options = form.choice_lists.get(question.choice_list, {})
                    mark = fingerprint(question.labels, options, answer.verdict)
                    decision = review.get(question.name)
                    pending = review.is_pending(question.name, mark)
                    status = "needs your review" if pending else decision.verdict
                    with st.expander(f"{question.name} — {status}", expanded=False):
                        ai_badge = verdict_badge(answer.verdict, prefix="AI said: ")
                        if decision is not None:
                            you_badge = verdict_badge(decision.verdict, prefix="You said: ")
                        else:
                            you_badge = (
                                '<span class="sc-badge sc-badge-unknown">'
                                "You said: not decided yet</span>"
                            )
                        st.markdown(
                            '<div class="sc-review-head">'
                            f'<span class="sc-qname">{question.name}</span>'
                            f"{ai_badge}{you_badge}"
                            "</div>",
                            unsafe_allow_html=True,
                        )
                        if not answer.readings:
                            st.caption(answer.note)
                        if answer.example_household:
                            st.markdown(
                                '<div class="sc-note">AI&#x27;s example household: '
                                f"{html.escape(answer.example_household)}</div>",
                                unsafe_allow_html=True,
                            )
                        if decision is not None:
                            how = "you agreed" if decision.agreed else "you changed it"
                            note = f" — note: {decision.note}" if decision.note else ""
                            st.success(
                                f"Your decision: {verdict_words(decision.verdict)} "
                                f"({how}){note}"
                            )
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

# --- 3. Run households --------------------------------------------------------

if step == 3:
    with st.container(key="step-content-3"):
        step_heading("What happens to each household?")
        findings, breakdown = run_simulation()
        checked, ticked, skipped = checked_questions()
        _, label_notes = check_labels(form)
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

        # --- households table: one row per example household ---------------------
        problem_findings = breakdown["meaning_flips"] + breakdown["label_problems"]
        source = form.languages[0]
        stats = {
            language: {"misrouted": 0, "lost": 0, "extra": 0}
            for language in form.languages
        }
        rows = []
        for finding in problem_findings:
            dependents = []
            for dependency in form.dependencies:
                if (
                    dependency.question == finding.question
                    and dependency.dependent not in dependents
                ):
                    dependents.append(dependency.dependent)
            for household in finding.households:
                cells = {language: [] for language in form.languages}
                misrouted_in = set()
                for dependent in dependents:
                    source_asked = dependent in household.asked.get(source, [])
                    for language in form.languages:
                        asked = dependent in household.asked.get(language, [])
                        cells[language].append(
                            {
                                "ok": asked == source_asked,
                                "text": f"{'Asked' if asked else 'Skipped'} {dependent}",
                            }
                        )
                        if asked != source_asked:
                            misrouted_in.add(language)
                            if source_asked and not asked:
                                stats[language]["lost"] += 1
                            elif not source_asked and asked:
                                stats[language]["extra"] += 1
                for language in misrouted_in:
                    stats[language]["misrouted"] += 1
                rows.append(
                    {
                        "household": finding.question,
                        "situation": household.description,
                        "cells": cells,
                    }
                )

        if rows:
            st.markdown(
                households_table_html(form.languages, rows), unsafe_allow_html=True
            )
            for language in form.languages:
                language_stats = stats[language]
                if language_stats["misrouted"]:
                    st.markdown(
                        banner_html(
                            "red",
                            misrouted_banner_text(
                                language,
                                language_stats["misrouted"],
                                len(rows),
                                language_stats["lost"],
                                language_stats["extra"],
                            ),
                        ),
                        unsafe_allow_html=True,
                    )
        else:
            st.caption("No household loses a follow-up question.")

        for finding in breakdown["nobody_skipped"]:
            st.markdown(
                banner_html(
                    "yellow",
                    f"{finding.question}: meaning changed, but no household is skipped "
                    "— no follow-up question depends on it.",
                ),
                unsafe_allow_html=True,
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

        _fix_left, fix_right = st.columns([3.4, 2])
        if fix_right.button(
            "Fix the wording and run again",
            key="go-fix",
            icon="🔁",
        ):
            st.session_state.step = 5
            st.rerun()

# --- 4. Yes/No labels ---------------------------------------------------------

if step == 4:
    with st.container(key="step-content-4"):
        step_heading("Are the Yes/No labels on the right codes?")
        label_flips, label_notes = check_labels(form)

        rows = []
        for question in controlling_questions(form):
            options = form.choice_lists.get(question.choice_list, {})
            if not options:
                continue
            for language in form.languages:
                words = WORDS.get(language_code(language))
                if words is None:
                    continue
                saved_yes = options.get("yes", {}).get(language, "")
                saved_no = options.get("no", {}).get(language, "")
                if not saved_yes and not saved_no:
                    continue
                question_flips = [
                    flip
                    for flip in label_flips
                    if flip.question == question.name and flip.language == language
                ]
                unrecognised = any(
                    text and meaning_of(text, words) is None
                    for text in (saved_yes, saved_no)
                )
                if question_flips:
                    status = "swapped"
                elif unrecognised:
                    status = "unknown"
                else:
                    status = "ok"
                rows.append(
                    {
                        "question": question.name,
                        "language": language,
                        "saved_yes": saved_yes,
                        "saved_no": saved_no,
                        "wrong_yes": any(f.stored_as == "yes" for f in question_flips),
                        "wrong_no": any(f.stored_as == "no" for f in question_flips),
                        "status": status,
                    }
                )
        st.markdown(labels_table_html(rows), unsafe_allow_html=True)

        means_words = {"yes": "Yes", "no": "No", "dk": "Don't know"}
        seen_banners = set()
        for flip in label_flips:
            key = (flip.language, flip.label, flip.stored_as)
            if key in seen_banners:
                continue
            seen_banners.add(key)
            means_word = means_words.get(flip.means, flip.means)
            st.markdown(
                banner_html(
                    "red",
                    f"{flip.language}: the label “{flip.label}” means “{means_word}” "
                    f"but is saved on the “{flip.stored_as}” code. A household whose "
                    f"true answer is “{means_word}” is recorded as “{flip.stored_as}” "
                    "instead.",
                ),
                unsafe_allow_html=True,
            )

        if label_notes:
            with st.expander("Labels that can't be checked", expanded=False):
                for note in label_notes:
                    st.markdown(
                        f"- can't tell — {note.list_name} ({note.language}): {note.reason}"
                    )

        if answers:
            _findings, breakdown = run_simulation()
            flipped_count = len(breakdown["meaning_flips"])
            no_effect_count = len(breakdown["nobody_skipped"])
        else:
            flipped_count = 0
            no_effect_count = 0
        swapped_count = len({flip.question for flip in label_flips})
        st.markdown(
            summary_line_html(flipped_count, swapped_count, no_effect_count),
            unsafe_allow_html=True,
        )

        _fix_left, fix_right = st.columns([3.4, 2])
        if fix_right.button(
            "Fix a Yes/No label and run again",
            key="go-fix-label",
            icon="🔁",
        ):
            st.session_state.step = 5
            st.rerun()

# --- 5. Fix the wording and run again -----------------------------------------

if step == 5:
    with st.container(key="step-content-5"):
        step_heading("Fix the wording and run again")
        if form is None:
            st.caption("Load a form first.")
        else:
            fix_results = st.session_state.setdefault("fix_results", {})
            fix_error = st.session_state.pop("fix_error", None)
            if fix_error:
                # A calm message when Gemini could not be asked (e.g. the
                # free daily limit is used up: try again after the reset).
                st.info(fix_error)

            source_language = form.languages[0]
            translated_languages = form.languages[1:]

            meaning_targets = [
                question
                for question in form.yes_no_questions
                if answers.get(question.name) is not None
                and review is not None
                and review.get(question.name) is not None
                and review.get(question.name).verdict == "MEANING CHANGED"
            ]

            if meaning_targets:
                st.markdown("#### Meaning changed questions")
                if requests_today_left <= 3:
                    st.warning(low_requests_text(requests_today_left))
                for question in meaning_targets:
                    with st.container(key=f"fix-card-meaning-{question.name}"):
                        st.markdown(
                            f'<div class="sc-fix-label">{html.escape(question.name)}</div>',
                            unsafe_allow_html=True,
                        )
                        inputs = {}
                        for language in translated_languages:
                            field_key = f"fix-meaning-{question.name}-{language}"
                            st.session_state.setdefault(
                                field_key, question.labels.get(language, "")
                            )
                            inputs[language] = st.text_input(
                                f"{language} · {question.name}",
                                key=field_key,
                            )
                        st.markdown(
                            f'<div class="sc-fix-source">{html.escape(source_language)}: '
                            f'{html.escape(question.labels.get(source_language, ""))}</div>',
                            unsafe_allow_html=True,
                        )
                        _left, right = st.columns([3.4, 2])
                        busy_box = st.empty()
                        if right.button(
                            "Run again",
                            key=f"fix-meaning-run-{question.name}",
                            type="primary",
                            icon="🔁",
                        ):
                            new_labels = dict(question.labels)
                            for language in translated_languages:
                                new_labels[language] = st.session_state.get(
                                    f"fix-meaning-{question.name}-{language}",
                                    question.labels.get(language, ""),
                                )

                            def show_busy(_try, _wait):
                                # Shown while waiting to retry a 503.
                                busy_box.info("Gemini is busy, trying again...")

                            # Clear the old result and old error first, so a
                            # stale box never shows next to a new error.
                            fix_results.pop(("meaning", question.name), None)
                            st.session_state.pop("fix_error", None)
                            result, error = fix_meaning(
                                form,
                                review,
                                answers,
                                question.name,
                                new_labels,
                                CACHE,
                                on_busy=show_busy,
                            )
                            busy_box.empty()
                            if error is not None:
                                st.session_state.fix_error = error
                            else:
                                st.session_state.pop("fix_error", None)
                                fix_results[("meaning", question.name)] = result
                            st.rerun()
                        result = fix_results.get(("meaning", question.name))
                        if result is not None:
                            changed = [
                                language
                                for language in translated_languages
                                if result.labels.get(language)
                                != question.labels.get(language)
                            ]
                            st.markdown(
                                fix_result_html(
                                    "meaning",
                                    result.before,
                                    result.after,
                                    verdict=result.verdict,
                                    source_language=source_language,
                                    languages=changed or translated_languages,
                                    note=result.note,
                                ),
                                unsafe_allow_html=True,
                            )
            else:
                st.caption(
                    "No question is marked meaning changed, so there is no wording to fix."
                )

            label_flips, _label_notes = check_labels(form)
            label_groups = []
            for flip in label_flips:
                group = (flip.question, flip.language)
                if group not in label_groups:
                    label_groups.append(group)
            if label_groups:
                st.markdown("#### Yes/No label problems")
                for question_name, language in label_groups:
                    question = next(
                        q for q in form.yes_no_questions if q.name == question_name
                    )
                    options = form.choice_lists.get(question.choice_list, {})
                    with st.container(key=f"fix-card-label-{question_name}-{language}"):
                        st.markdown(
                            f'<div class="sc-fix-label">{html.escape(question_name)} '
                            f'<span class="sc-fix-source">{html.escape(language)}</span></div>',
                            unsafe_allow_html=True,
                        )
                        yes_key = f"fix-label-{question_name}-{language}-yes"
                        no_key = f"fix-label-{question_name}-{language}-no"
                        st.session_state.setdefault(
                            yes_key, options.get("yes", {}).get(language, "")
                        )
                        st.session_state.setdefault(
                            no_key, options.get("no", {}).get(language, "")
                        )
                        yes_col, no_col = st.columns(2)
                        yes_col.text_input(
                            f'{language} · label saved as "yes"', key=yes_key
                        )
                        no_col.text_input(
                            f'{language} · label saved as "no"', key=no_key
                        )
                        _left, right = st.columns([3.4, 2])
                        if right.button(
                            "Run again",
                            key=f"fix-label-run-{question_name}-{language}",
                            type="primary",
                            icon="🔁",
                        ):
                            fix_results.pop(("label", question_name, language), None)
                            st.session_state.pop("fix_error", None)
                            fix_results[("label", question_name, language)] = fix_label(
                                form,
                                question_name,
                                language,
                                {
                                    "yes": st.session_state.get(yes_key, ""),
                                    "no": st.session_state.get(no_key, ""),
                                },
                            )
                            st.rerun()
                        result = fix_results.get(("label", question_name, language))
                        if result is not None:
                            st.markdown(
                                fix_result_html(
                                    "label",
                                    result.before,
                                    result.after,
                                    languages=[language],
                                    note=result.note,
                                ),
                                unsafe_allow_html=True,
                            )

            if not meaning_targets and not label_groups:
                st.caption(
                    "Nothing to fix: no question is marked meaning changed and no "
                    "Yes/No label sits on the wrong code."
                )

# --- FAQ at the bottom of the page, and a simple footer -----------------------

st.markdown("---")
with st.container(key="faq-section"):
    if "faq_open" not in st.session_state:
        st.session_state.faq_open = [False] * len(FAQ)
    all_open = all(st.session_state.faq_open)
    all_closed = not any(st.session_state.faq_open)
    title_col, control_col = st.columns([5, 3], vertical_alignment="center")
    with title_col:
        st.subheader("Frequently asked questions")
    with control_col:
        with st.container(key="faq-controls"):
            expand_col, collapse_col = st.columns([1, 1])
            with expand_col:
                if st.button(
                    "Expand all",
                    key="faq-expand-all",
                    type="primary" if all_open else "tertiary",
                ):
                    st.session_state.faq_open = [True] * len(FAQ)
                    st.rerun()
            with collapse_col:
                if st.button(
                    "Collapse all",
                    key="faq-collapse-all",
                    type="primary" if all_closed else "tertiary",
                ):
                    st.session_state.faq_open = [False] * len(FAQ)
                    st.rerun()
    for index, (question, answer) in enumerate(FAQ):
        with st.expander(question, expanded=st.session_state.faq_open[index]):
            st.markdown(answer)
st.markdown(footer_html(), unsafe_allow_html=True)
