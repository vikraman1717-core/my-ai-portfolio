# Fact-to-Quiz Studio

A Streamlit app that turns a facts CSV into grounded multiple-choice questions using Groq.

## Setup

1. Install the packages with `pip install -r requirements.txt`.
2. Copy `.env.example` to `.env` and replace the placeholder with your Groq API key.
   The key is read from `GROQ_API_KEY`; you can instead set that environment variable.
3. Start the app with `streamlit run app.py`.

The included `topic_facts.csv` loads by default. Upload another CSV to use a different
dataset. CSV files must contain `fact_id`, `subject`, `topic`, `fact`, and `difficulty`
columns, and each `fact_id` must be unique.

## Features

- Filter facts by subject, topic, and difficulty.
- Generate one four-option question per selected fact. The source fact is used as the
  correct answer; Groq supplies the question, three distractors, and a one-line explanation.
- Preview answers, take the quiz and see a score, or download questions as LMS-ready CSV
  and JSON.
