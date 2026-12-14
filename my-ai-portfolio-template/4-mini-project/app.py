import hashlib
import json
import os
import random
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from groq import APIError, Groq


REQUIRED_COLUMNS = ["fact_id", "subject", "topic", "fact", "difficulty"]
DEFAULT_MODEL = "llama-3.3-70b-versatile"
OPTION_LABELS = ["A", "B", "C", "D"]

load_dotenv()


def validate_facts(dataframe):
    dataframe = dataframe.copy()
    dataframe.columns = [str(column).strip() for column in dataframe.columns]

    duplicates = dataframe.columns[dataframe.columns.duplicated()].tolist()
    if duplicates:
        raise ValueError(f"Duplicate column names found: {', '.join(duplicates)}.")

    missing_columns = [column for column in REQUIRED_COLUMNS if column not in dataframe.columns]
    if missing_columns:
        raise ValueError(
            "The CSV is missing required columns: "
            f"{', '.join(missing_columns)}. Required columns are "
            f"{', '.join(REQUIRED_COLUMNS)}."
        )

    if dataframe.empty:
        raise ValueError("The CSV has headers but no fact rows.")

    for column in REQUIRED_COLUMNS:
        dataframe[column] = dataframe[column].astype("string").str.strip()

    blank_rows = {}
    for column in REQUIRED_COLUMNS:
        missing = dataframe[column].isna() | dataframe[column].eq("")
        if missing.any():
            blank_rows[column] = [str(index + 2) for index in dataframe.index[missing][:10]]

    if blank_rows:
        details = "; ".join(
            f"{column} is blank on CSV row(s) {', '.join(rows)}"
            for column, rows in blank_rows.items()
        )
        raise ValueError(f"Every fact must have all required values. {details}.")

    duplicate_ids = dataframe["fact_id"].duplicated(keep=False)
    if duplicate_ids.any():
        ids = dataframe.loc[duplicate_ids, "fact_id"].drop_duplicates().tolist()
        raise ValueError(f"fact_id values must be unique. Duplicates: {', '.join(ids[:10])}.")

    return dataframe


def read_uploaded_csv(uploaded_file):
    try:
        return validate_facts(pd.read_csv(uploaded_file))
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError, ValueError) as error:
        raise ValueError(f"Could not use the uploaded CSV: {error}") from error


def load_sample_csv():
    sample_path = Path(__file__).with_name("topic_facts.csv")
    if not sample_path.is_file():
        return None

    try:
        return validate_facts(pd.read_csv(sample_path))
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError, ValueError) as error:
        st.error(f"The bundled topic_facts.csv could not be loaded: {error}")
        return None


def generate_question(client, fact_row, model):
    response = client.chat.completions.create(
        model=model,
        temperature=0.4,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": (
                    "Create a single educational multiple-choice question using only the supplied fact. "
                    "Return a JSON object with exactly these fields: question (string), distractors "
                    "(array of exactly three strings), and explanation (one concise sentence). "
                    "The distractors must be plausible for the same subject but clearly contradicted "
                    "by the supplied fact; do not make them alternative true answers. Do not include "
                    "the correct answer in distractors. The question must have the supplied fact as "
                    "its unambiguous answer. Do not add facts that are not in the source."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "subject": fact_row["subject"],
                        "topic": fact_row["topic"],
                        "difficulty": fact_row["difficulty"],
                        "source_fact": fact_row["fact"],
                    },
                    ensure_ascii=False,
                ),
            },
        ],
    )

    content = response.choices[0].message.content
    if not content:
        raise ValueError("Groq returned an empty response.")

    generated = json.loads(content)
    if not isinstance(generated, dict):
        raise ValueError("The generated response must be a JSON object.")

    question = generated.get("question")
    distractors = generated.get("distractors")
    explanation = generated.get("explanation")

    if not isinstance(question, str) or not question.strip():
        raise ValueError("The generated question is missing or invalid.")
    if not isinstance(distractors, list) or len(distractors) != 3:
        raise ValueError("The generated response must contain exactly three distractors.")
    if not all(isinstance(item, str) and item.strip() for item in distractors):
        raise ValueError("One or more generated distractors are empty or invalid.")
    if not isinstance(explanation, str) or not explanation.strip():
        raise ValueError("The generated explanation is missing or invalid.")

    correct_answer = fact_row["fact"]
    options = [correct_answer] + [" ".join(item.split()) for item in distractors]
    normalized_options = [option.casefold() for option in options]
    if len(set(normalized_options)) != 4:
        raise ValueError("The generated options contain duplicates or repeat the correct answer.")

    random.shuffle(options)
    return {
        "fact_id": fact_row["fact_id"],
        "subject": fact_row["subject"],
        "topic": fact_row["topic"],
        "difficulty": fact_row["difficulty"],
        "question": " ".join(question.split()),
        "options": options,
        "correct_answer": correct_answer,
        "explanation": " ".join(explanation.split()),
    }


def selection_fingerprint(facts):
    source = json.dumps(facts, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def questions_to_csv(questions):
    rows = []
    for item in questions:
        correct_index = item["options"].index(item["correct_answer"])
        row = {
            "fact_id": item["fact_id"],
            "subject": item["subject"],
            "topic": item["topic"],
            "difficulty": item["difficulty"],
            "question": item["question"],
        }
        row.update(
            {f"option_{label.lower()}": option for label, option in zip(OPTION_LABELS, item["options"])}
        )
        row.update(
            {
                "correct_option": OPTION_LABELS[correct_index],
                "correct_answer": item["correct_answer"],
                "explanation": item["explanation"],
            }
        )
        rows.append(row)
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8-sig")


st.set_page_config(page_title="Fact-to-Quiz Studio", layout="wide")
st.title("Fact-to-Quiz Studio")
st.caption("Turn a set of curriculum facts into grounded multiple-choice questions.")

uploaded_file = st.file_uploader("Upload a facts CSV", type=["csv"])
if uploaded_file is not None:
    try:
        facts = read_uploaded_csv(uploaded_file)
    except ValueError as error:
        st.error(str(error))
        st.stop()
    st.success(f"Loaded {len(facts)} facts from {uploaded_file.name}.")
else:
    facts = load_sample_csv()
    if facts is None:
        st.info("Upload a CSV to get started. Required columns: " + ", ".join(REQUIRED_COLUMNS))
        st.stop()
    st.info("Using the included topic_facts.csv. Upload another CSV above to replace it.")

with st.expander("CSV preview", expanded=False):
    st.dataframe(facts, use_container_width=True, hide_index=True)

st.subheader("Choose facts")
subject_options = sorted(facts["subject"].unique().tolist())
selected_subjects = st.multiselect("Subject", subject_options, default=subject_options)

subject_facts = facts[facts["subject"].isin(selected_subjects)]
topic_options = sorted(subject_facts["topic"].unique().tolist())
selected_topics = st.multiselect("Topic", topic_options, default=topic_options)

topic_facts = subject_facts[subject_facts["topic"].isin(selected_topics)]
difficulty_options = sorted(topic_facts["difficulty"].unique().tolist())
selected_difficulties = st.multiselect(
    "Difficulty", difficulty_options, default=difficulty_options
)

selected_facts = topic_facts[topic_facts["difficulty"].isin(selected_difficulties)]
fact_records = selected_facts[REQUIRED_COLUMNS].to_dict(orient="records")
current_signature = selection_fingerprint(fact_records)
st.caption(f"{len(selected_facts)} fact(s) selected. One Groq request will be made per fact.")

with st.expander("Groq API setup", expanded=False):
    st.markdown(
        "Add your key as `GROQ_API_KEY` in a local `.env` file (copy `.env.example`), "
        "or set it as an environment variable. The key is read locally and is not included "
        "in downloaded files."
    )

model = os.getenv("GROQ_MODEL", DEFAULT_MODEL)
if st.button(
    f"Generate {len(selected_facts)} question(s)",
    type="primary",
    disabled=selected_facts.empty,
):
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        st.error("GROQ_API_KEY is not set. Add it to .env or your environment, then try again.")
    else:
        client = Groq(api_key=api_key)
        generated_questions = []
        progress = st.progress(0, text="Preparing questions...")
        failed = False

        for index, (_, fact) in enumerate(selected_facts.iterrows()):
            row = {column: str(fact[column]) for column in REQUIRED_COLUMNS}
            progress.progress(
                index / len(selected_facts),
                text=f"Generating question {index + 1} of {len(selected_facts)}...",
            )
            try:
                generated_questions.append(generate_question(client, row, model))
            except (APIError, ValueError, TypeError, IndexError, KeyError) as error:
                st.error(f"Could not generate a question for {row['fact_id']}: {error}")
                failed = True
                break

        if not failed:
            st.session_state["generated_questions"] = generated_questions
            st.session_state["generated_signature"] = current_signature
            st.session_state.pop("quiz_submitted_signature", None)
            st.session_state.pop("quiz_answers", None)
            progress.progress(1.0, text="All questions generated.")

questions = st.session_state.get("generated_questions", [])
has_current_questions = (
    bool(questions)
    and st.session_state.get("generated_signature") == current_signature
)

if has_current_questions:
    st.divider()
    st.subheader("Generated questions")
    st.download_button(
        "Download LMS CSV",
        data=questions_to_csv(questions),
        file_name="quiz_questions.csv",
        mime="text/csv",
    )
    st.download_button(
        "Download questions as JSON",
        data=json.dumps(questions, ensure_ascii=False, indent=2).encode("utf-8"),
        file_name="quiz_questions.json",
        mime="application/json",
    )

    display_mode = st.radio(
        "How would you like to use these questions?",
        ["Preview and reveal answers", "Take the quiz"],
        horizontal=True,
    )

    if display_mode == "Preview and reveal answers":
        for index, item in enumerate(questions, start=1):
            st.markdown(f"**{index}. {item['question']}**")
            for label, option in zip(OPTION_LABELS, item["options"]):
                st.write(f"{label}. {option}")
            with st.expander("Reveal answer and explanation", expanded=False):
                st.success(f"Correct answer: {item['correct_answer']}")
                st.write(item["explanation"])
            st.write("")
    else:
        signature = st.session_state["generated_signature"]
        answer_keys = [f"quiz_answer_{signature}_{index}" for index in range(len(questions))]
        with st.form(f"quiz_form_{signature}"):
            for index, item in enumerate(questions):
                st.markdown(f"**{index + 1}. {item['question']}**")
                st.radio(
                    "Choose one answer",
                    item["options"],
                    index=None,
                    key=answer_keys[index],
                    label_visibility="collapsed",
                )
            submitted = st.form_submit_button("Submit quiz", type="primary")

        if submitted:
            answers = [st.session_state.get(key) for key in answer_keys]
            score = sum(
                answer == item["correct_answer"]
                for answer, item in zip(answers, questions)
            )
            st.session_state["quiz_answers"] = answers
            st.session_state["quiz_score"] = score
            st.session_state["quiz_submitted_signature"] = signature

        if st.session_state.get("quiz_submitted_signature") == signature:
            answers = st.session_state["quiz_answers"]
            score = st.session_state["quiz_score"]
            st.success(f"Your score: {score} out of {len(questions)}.")
            for index, (item, answer) in enumerate(zip(questions, answers), start=1):
                if answer == item["correct_answer"]:
                    st.markdown(f"**{index}. Correct**")
                else:
                    selected_answer = answer if answer is not None else "No answer selected"
                    st.markdown(f"**{index}. Incorrect** — Your answer: {selected_answer}")
                st.write(f"Correct answer: {item['correct_answer']}")
                st.caption(item["explanation"])
