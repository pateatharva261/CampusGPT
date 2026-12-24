"""End-to-end student queries using disposable MongoDB, Chroma and PDF data."""

import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from groq import APIStatusError

from app.rag import retriever as rag
from tests.test_college_admin import LocalCollegeApp, pdf


class StudentTests(LocalCollegeApp):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.students = {}
        for name, college in (("first", "06146"), ("second", "06146"), ("other", "06175")):
            user = {"name": name, "department": "AIML", "email": f"{name}@{cls.domains[college]}", "college_id": college}
            cls.db.students.insert_one(user)
            cls.students[name] = cls.token(user, "student")

    def ask(self, question, **kwargs):
        response = self.api.post("/student/query", headers=self.students["first"],
                                 json={"question": question, **kwargs})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["content-type"].startswith("text/event-stream"))
        self.assertTrue(response.text.endswith("\n\n"))
        return [json.loads(block.removeprefix("data: ")) for block in response.text.strip().split("\n\n")]

    def test_student_auth_and_errors(self):
        self.assertEqual(self.api.get("/student/sessions").status_code, 401)
        for path in ("/student/sessions", "/student/pdf/guide.pdf"):
            self.assertEqual(self.api.get(path, headers=self.admins["06146"]).status_code, 403)
        self.assertEqual(self.api.post("/student/query", headers=self.admins["06146"],
                                       json={"question": "test"}).status_code, 403)
        for body in ({"question": " "}, {"question": "test", "college_id": "06175"}):
            self.assertEqual(self.api.post("/student/query", headers=self.students["first"],
                                           json=body).status_code, 422)
        with patch.object(rag, "retrieve_sources", side_effect=RuntimeError("private error")), \
                self.assertLogs("app.api.student", level="ERROR"):
            events = self.ask("Temporary outage")
        self.assertEqual(events[-1]["step"], "error")
        self.assertNotIn("private error", str(events))
        self.assertIsNone(self.db.unanswered_queries.find_one({"question": "Temporary outage"}))

    def test_citations_history_and_pdf_isolation(self):
        question = "When does course registration close?"
        content = pdf("Course registration closes on March 12.")
        own = self.upload(content).json()["doc_id"]
        foreign = self.upload(pdf("Course registration closes on June 15."), "06175").json()["doc_id"]
        archived = self.upload(pdf("Course registration closes on July 7.")).json()["doc_id"]
        self.assertEqual(self.update(archived, "archived").status_code, 200)
        filters = self.api.get("/student/filters", headers=self.students["first"])
        self.assertEqual(filters.status_code, 404)
        docs = self.api.get("/admin/documents", headers=self.admins["06146"]).json()
        self.assertEqual({d["doc_id"] for d in docs}, {own, archived})
        self.assertEqual(rag.retrieve_sources(question, "06146", "AIML", "2024"), [])
        with patch.object(rag, "ChatGroq") as groq:
            invoke = groq.return_value.bind.return_value.invoke
            invoke.return_value.content = '{"claims":[{"answer":"March 12.","evidence":[1]}]}'
            events = self.ask(question)
            self.assertEqual(events[:3], [{"step": "embedding"}, {"step": "retrieving", "sources_found": 1},
                                          {"step": "generating"}])
            excerpts = json.loads(invoke.call_args.args[0][1].content)["excerpts"]
            self.assertEqual([e["text"] for e in excerpts], ["Course registration closes on March 12."])
            final = events[-1]
            self.assertEqual(final["step"], "final")
            self.assertEqual(final["sources"], [{"filename": "guide.pdf", "page_number": 2,
                                                 "snippet": "Course registration closes on March 12.", "doc_id": own}])
            self.assertIn("guide.pdf, p. 2", final["answer"])
            session = final["session_id"]
            followup = self.ask("What is the mass of Jupiter?", session_id=session)
            self.assertEqual(followup[1]["sources_found"], 0)
            self.assertEqual(followup[-1]["sources"], [])
            self.assertEqual(followup[-1]["answer"], rag.NO_ANSWER)
            self.assertEqual(followup[-1]["session_id"], session)
            invoke.assert_called_once()

        for college, expected in (("06146", ["What is the mass of Jupiter?"]), ("06175", [])):
            report = self.api.get("/admin/unanswered-queries", headers=self.admins[college]).json()
            self.assertEqual([q["question"] for q in report], expected)
        mine = self.students["first"]
        history = self.api.get("/student/sessions", headers=mine).json()
        self.assertEqual(history[0]["session_id"], session)
        self.assertEqual(len(history[0]["messages"]), 2)
        self.assertEqual(history[0]["messages"][0]["sources"], final["sources"])
        self.assertEqual([m["sources_found"] for m in history[0]["messages"]], [1, 0])
        self.assertNotIn("department", history[0]["messages"][0])
        self.assertNotIn("college_id", history[0])
        for name in ("second", "other"):
            headers = self.students[name]
            self.assertEqual(self.api.get("/student/sessions", headers=headers).json(), [])
            res = self.api.post("/student/query", headers=headers, json={"question": "Hi", "session_id": session})
            self.assertEqual(res.status_code, 404)

        url = "/student/pdf/guide.pdf"
        response = self.api.get(url, headers=mine)
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertEqual(response.content, content)
        for invalid in (foreign, archived, "invalid"):
            self.assertEqual(self.api.get(url, params={"doc_id": invalid}, headers=mine).status_code, 404)
        self.assertEqual(self.api.get("/student/pdf/..%5Cguide.pdf", headers=mine).status_code, 404)
        self.upload(pdf("Different edition."))
        self.assertEqual(self.api.get(url, headers=mine).status_code, 409)
        self.assertEqual(self.api.get(url, params={"doc_id": own}, headers=mine).content, content)
        self.assertEqual(self.update(own, "archived").status_code, 200)
        self.assertEqual(self.api.get(url, params={"doc_id": own}, headers=mine).status_code, 404)

    def test_unavailable_model_fallback(self):
        doc = rag.Document(page_content="Maintain 80% attendance.", metadata={
            "filename": "policy.pdf", "page_number": 6, "academic_year": "BE",
        })
        response = httpx.Response(404, request=httpx.Request("POST", "https://example.invalid/"))
        missing = APIStatusError("Unavailable", response=response, body={"error": {"code": "model_not_found"}})
        valid = SimpleNamespace(content=json.dumps({"claims": [
            {"answer": "80% attendance.", "evidence": [1]}
        ]}))
        with patch.dict(os.environ, GROQ_MODEL=rag.CHAT_MODEL), patch.object(rag, "ChatGroq") as chat:
            invoke = chat.return_value.bind.return_value.invoke
            invoke.side_effect = [missing, valid]
            with self.assertLogs("app.rag.retriever", level="WARNING"):
                answer, sources = rag.generate_answer("Attendance?", [doc])
            self.assertEqual([c.kwargs["model"] for c in chat.call_args_list], [rag.CHAT_MODEL, rag.FALLBACK_MODEL])
            self.assertEqual(invoke.call_args_list[0], invoke.call_args_list[1])
            self.assertEqual(answer, "80% attendance. [policy.pdf, p. 6]")
            self.assertEqual(sources[0]["page_number"], 6)
            invoke.reset_mock()
            invoke.side_effect = APIStatusError("Unrelated error", response=response, body={"code": "not_found"})
            with self.assertRaises(APIStatusError):
                rag.generate_answer("Attendance?", [doc])
            invoke.assert_called_once()
            invoke.side_effect = [missing, missing]
            with patch("app.api.student._sources", return_value=[doc]), self.assertLogs("app.rag.retriever", level="WARNING"):
                events = self.ask("Attendance?")
            self.assertEqual(events[-1]["step"], "error")
            self.assertIn("no available model", events[-1]["message"])

    def test_unanswered_with_candidates(self):
        question = "Which office handles appeals?"
        doc = rag.Document(page_content="The registration office is open.", metadata={
            "filename": "policy.pdf", "page_number": 1, "academic_year": "BE",
        })
        with patch("app.api.student._sources", return_value=[doc] * 3), patch.object(rag, "ChatGroq") as chat:
            chat.return_value.bind.return_value.invoke.return_value.content = '{"claims":[]}'
            events = self.ask(question)
        self.assertEqual(events[1]["sources_found"], 3)
        self.assertEqual(events[-1]["sources"], [])
        self.assertEqual(events[-1]["answer"], rag.NO_ANSWER)
        logged = self.db.unanswered_queries.find_one({"question": question})
        self.assertEqual((logged["college_id"], logged["department"]), ("06146", "AIML"))

    def test_multiple_evidence_sentences_and_invalid_ids(self):
        doc = rag.Document(page_content="Two certificates are required. See the list. Finish by May 2026.",
                           metadata={"doc_id": "abc", "filename": "policy.pdf", "page_number": 5})
        evidence = rag._evidence([doc])
        claim = {"answer": "Two by May 2026.", "evidence": [1, 3]}
        answer, pages = rag._render(json.dumps({"claims": [claim]}), evidence)
        self.assertEqual(answer, "Two by May 2026. [policy.pdf, p. 5]")
        self.assertEqual(len(pages), 1)
        self.assertEqual(pages[0]["snippet"], "Two certificates are required.\nFinish by May 2026.")
        for invalid in ([], [True], [0], [1, 4], ["1"], None):
            claim["evidence"] = invalid
            self.assertEqual(rag._render(json.dumps({"claims": [claim]}), evidence), (rag.NO_ANSWER, []))

    def test_split_table_keeps_program_columns(self):
        path = self.root / "layout.pdf"
        with rag.fitz.open() as pdf:
            page = pdf.new_page()
            for y in (40, 70, 100, 130):
                page.draw_line((40, y), (440, y))
            for x in (40, 140, 240, 340, 440):
                page.draw_line((x, 70 if x in (140, 340) else 40), (x, 130))
            rows = [["Engineering", "", "Design", ""], ["Category", "Increase"] * 2,
                    ["2", "Over 2 LPA", "2", "Over 3 LPA"]]
            for i, row in enumerate(rows):
                for j, value in enumerate(row):
                    page.insert_text((46 + j * 100, 60 + i * 30), value)
            pdf.save(path)
            text = page.get_text("text", sort=True)
        split = text.index("Category")
        chunks = [rag.Document(page_content=part, metadata={"doc_id": "layout", "page_number": 1})
                  for part in (text[split:], text[:split])]
        evidence = rag._evidence(rag.restore_tables(chunks, self.root))
        self.assertEqual([d.page_content for d in evidence], [
            "Engineering | Category: 2 | Increase: Over 2 LPA",
            "Design | Category: 2 | Increase: Over 3 LPA",
        ])

    def test_threshold_and_invalid_quote(self):
        meta = {
            "college_id": "06146", "doc_id": "doc-1", "status": "active",
            "filename": "demo.pdf", "page_number": 1, "department": "AIML", "academic_year": "FE",
        }
        doc = rag.Document(page_content="Evidence", metadata=meta)
        with patch.object(rag, "_collection") as collection, \
                patch.object(rag, "get_embeddings_sync", return_value=[[0.1, 0.2]]):
            collection.return_value.count.return_value = 2
            query = collection.return_value.query
            query.return_value = {
                "documents": [["Evidence", "Weak"]],
                "metadatas": [[meta, meta]],
                "distances": [[0.65, 0.651]],
            }
            self.assertEqual(rag.retrieve_sources("Question", "06146", "AIML", active_doc_ids=["doc-1"]), [doc])
            self.assertEqual(query.call_args.kwargs["n_results"], 2)
            self.assertEqual(
                query.call_args.kwargs["where"],
                {"$and": [{"college_id": {"$eq": "06146"}}, {"department": {"$eq": "AIML"}},
                          {"doc_id": {"$in": ["doc-1"]}}]},
            )
        raw = '{"claims":[{"answer":"Unsupported","source":1,"quote":"invented"}]}'
        self.assertEqual(rag._render(raw, [doc]), (rag.NO_ANSWER, []))


if __name__ == "__main__":
    unittest.main()
