import io
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

import app


def facts_frame(*rows):
    return pd.DataFrame(
        rows,
        columns=app.REQUIRED_COLUMNS,
    )


def fact_row(fact="A stack is a last-in, first-out (LIFO) data structure."):
    return {
        "fact_id": "T001",
        "subject": "Data Structures",
        "topic": "Stack",
        "fact": fact,
        "difficulty": "Easy",
    }


def fake_client(payload):
    response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=json.dumps(payload))
            )
        ]
    )
    completions = SimpleNamespace(create=lambda **kwargs: response)
    return SimpleNamespace(
        chat=SimpleNamespace(completions=completions)
    )


class ValidateFactsTests(unittest.TestCase):
    def test_valid_sample_csv_has_required_columns(self):
        sample = pd.read_csv(Path(__file__).parents[1] / "topic_facts.csv")
        validated = app.validate_facts(sample)
        self.assertEqual(list(validated[app.REQUIRED_COLUMNS].columns), app.REQUIRED_COLUMNS)

    def test_column_names_and_values_are_trimmed(self):
        frame = facts_frame([" T001 ", " OS ", " Kernel ", " The kernel manages resources. ", " Easy "])
        frame.columns = [f" {column} " for column in frame.columns]
        validated = app.validate_facts(frame)
        self.assertEqual(validated.iloc[0]["fact_id"], "T001")
        self.assertEqual(validated.iloc[0]["fact"], "The kernel manages resources.")

    def test_missing_required_column_is_rejected(self):
        frame = pd.DataFrame([{"fact_id": "T001", "fact": "A fact."}])
        with self.assertRaisesRegex(ValueError, "missing required columns"):
            app.validate_facts(frame)

    def test_empty_dataframe_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "no fact rows"):
            app.validate_facts(facts_frame())

    def test_blank_required_value_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must have all required values"):
            app.validate_facts(facts_frame(["T001", "OS", "Kernel", "", "Easy"]))

    def test_duplicate_column_names_after_trimming_are_rejected(self):
        frame = facts_frame(["T001", "OS", "Kernel", "A fact.", "Easy"])
        frame.columns = ["fact_id", "subject", "topic", " fact ", "fact"]
        with self.assertRaisesRegex(ValueError, "Duplicate column names"):
            app.validate_facts(frame)

    def test_duplicate_fact_ids_are_rejected(self):
        first = ["T001", "OS", "Kernel", "The kernel manages resources.", "Easy"]
        second = ["T001", "OS", "Process", "A process is executing.", "Easy"]
        with self.assertRaisesRegex(ValueError, "fact_id values must be unique"):
            app.validate_facts(facts_frame(first, second))

    def test_short_fact_is_accepted_as_input_without_expanding_it(self):
        short_fact = "A stack is LIFO."
        validated = app.validate_facts(facts_frame(["T001", "Data Structures", "Stack", short_fact, "Easy"]))
        self.assertEqual(validated.iloc[0]["fact"], short_fact)

    def test_contradictory_facts_are_kept_as_separate_source_rows(self):
        first = ["T001", "Science", "Example", "The sample is hot.", "Easy"]
        second = ["T002", "Science", "Example", "The sample is cold.", "Easy"]
        validated = app.validate_facts(facts_frame(first, second))
        self.assertEqual(validated["fact"].tolist(), ["The sample is hot.", "The sample is cold."])

    def test_uploaded_malformed_csv_is_reported_as_value_error(self):
        with self.assertRaisesRegex(ValueError, "Could not use the uploaded CSV"):
            app.read_uploaded_csv(io.StringIO('"unterminated'))


class QuestionGenerationTests(unittest.TestCase):
    def test_valid_question_has_four_unique_options_and_correct_answer(self):
        payload = {
            "question": "How does a stack order items?",
            "distractors": ["FIFO", "Random order", "Priority order"],
            "explanation": "A stack uses last-in, first-out ordering.",
        }
        with patch.object(app.random, "shuffle", side_effect=lambda values: None):
            generated = app.generate_question(fake_client(payload), fact_row(), "test-model")
        self.assertEqual(len(generated["options"]), 4)
        self.assertEqual(len(set(generated["options"])), 4)
        self.assertIn(generated["correct_answer"], generated["options"])

    def test_ambiguous_fact_rejection_response_is_rejected_by_schema_validation(self):
        payload = {
            "question": "",
            "distractors": ["", "", ""],
            "explanation": "The fact cannot support a reliable question.",
        }
        with self.assertRaisesRegex(ValueError, "question is missing or invalid"):
            app.generate_question(fake_client(payload), fact_row("It is."), "test-model")

    def test_repeated_or_correct_answer_distractor_is_rejected(self):
        payload = {
            "question": "How does a stack order items?",
            "distractors": [
                "FIFO",
                "A stack is a last-in, first-out (LIFO) data structure.",
                "FIFO",
            ],
            "explanation": "A stack uses last-in, first-out ordering.",
        }
        with self.assertRaisesRegex(ValueError, "duplicates or repeat"):
            app.generate_question(fake_client(payload), fact_row(), "test-model")

    def test_question_csv_records_correct_option_label(self):
        question = {
            "fact_id": "T001",
            "subject": "Data Structures",
            "topic": "Stack",
            "difficulty": "Easy",
            "question": "How does a stack order items?",
            "options": ["FIFO", "Random", "LIFO", "Priority"],
            "correct_answer": "LIFO",
            "explanation": "A stack uses LIFO order.",
        }
        csv_text = app.questions_to_csv([question]).decode("utf-8-sig")
        row = pd.read_csv(io.StringIO(csv_text)).iloc[0]
        self.assertEqual(row["correct_option"], "C")
        self.assertEqual(row["option_c"], "LIFO")


if __name__ == "__main__":
    unittest.main()
