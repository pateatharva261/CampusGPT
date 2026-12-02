"""Offline check that RAG grounding remains while student citations are suppressed."""

from types import SimpleNamespace
import unittest

from app.rag.rag_chain import PROMPT_TEMPLATE, generate_answer


class FakeRetriever:
    def invoke(self, _question):
        return [
            SimpleNamespace(
                page_content="Students must maintain 75 percent attendance.",
                metadata={"source": "attendance_policy.pdf", "page_number": 2},
            )
        ]


class FakeLLM:
    def __init__(self):
        self.messages = None

    def invoke(self, messages):
        self.messages = messages
        return SimpleNamespace(content="The attendance requirement is 75 percent.")


class RagChainStudentDisplayTests(unittest.TestCase):
    def test_answer_stays_context_grounded_and_sources_remain_internal_metadata(self):
        llm = FakeLLM()
        result = generate_answer("What is the attendance requirement?", FakeRetriever(), llm)
        prompt_text = "\n".join(message.content for message in llm.messages)

        self.assertEqual(result["answer"], "The attendance requirement is 75 percent.")
        self.assertIn("ONLY the provided context", PROMPT_TEMPLATE)
        self.assertIn("Students must maintain 75 percent attendance.", prompt_text)
        self.assertIn("Do not include citations, source names, filenames, page numbers", PROMPT_TEMPLATE)
        self.assertEqual(result["sources"], [{"document": "attendance_policy.pdf", "page": 2}])


if __name__ == "__main__":
    unittest.main()
