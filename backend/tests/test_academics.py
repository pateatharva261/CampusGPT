"""Real MongoDB, PDF and Chroma isolation checks for department assignments."""

import json
from unittest.mock import patch

from app.rag import retriever as rag
from tests.test_college_admin import LocalCollegeApp, pdf


class AcademicTests(LocalCollegeApp):
    def post_pdf(self, department, year="FE", college="06146", day=4):
        fields = {"department": department}
        if year is not None:
            fields["academic_year"] = year
        data = pdf(f"Course registration closes on March {day}.")
        return self.api.post("/api/documents/upload", headers=self.admins[college], data=fields,
                             files={"file": ("registration.pdf", data, "application/pdf")})

    def test_catalog_management(self):
        admin = self.admins["06146"]
        other = self.admins["06175"]
        for catalog, name in [("departments", "Robotics"), ("academic-years", "Year Five")]:
            url = "/api/admin/academics/" + catalog
            self.assertEqual(self.api.get(url, headers=self.admins["pending"]).status_code, 403)
            created = self.api.post(url, headers=admin, json={"name": name})
            self.assertEqual(created.status_code, 201)
            duplicate = self.api.post(url, headers=admin, json={"name": " " + name.lower() + " "})
            self.assertEqual(duplicate.status_code, 409)
            self.assertNotIn(name, [item["name"] for item in self.api.get(url, headers=other).json()])
            endpoint = url + "/" + created.json()["id"]
            self.assertEqual(self.api.patch(endpoint, headers=other, json={"active": False}).status_code, 404)
            self.assertFalse(self.api.patch(endpoint, headers=admin, json={"active": False}).json()["active"])
            bad = self.post_pdf(name) if catalog == "departments" else self.post_pdf("IT", name)
            self.assertEqual(bad.status_code, 422)
            self.assertTrue(self.api.patch(endpoint, headers=admin, json={"active": True}).json()["active"])
        self.assertEqual(self.post_pdf("Robotics", college="06175").status_code, 422)
        self.assertEqual(self.post_pdf("IT", "Year Five", college="06175").status_code, 422)
        self.assertEqual(self.post_pdf("").status_code, 422)
        self.assertEqual(self.post_pdf("unknown").status_code, 422)
        for year in (None, "", "  ", "All years", "unknown"):
            self.assertEqual(self.post_pdf("IT", year).status_code, 422)
        self.assertEqual(self.api.post("/api/documents/upload", headers=admin, data={"academic_year": "FE"},
                                       files={"file": ("test.pdf", pdf("Test"), "application/pdf")}).status_code, 422)

    def test_student_access_changes_and_general(self):
        user = {"college_id": "06146", "name": "Student", "email": "reader@mitaoe.ac.in", "department": "General"}
        self.db.students.insert_one(user)
        headers = self.token(user, "student")
        assignment = f"/api/admin/students/{user['_id']}/department"
        change = {"department": "AIML"}
        self.assertEqual(self.api.patch(assignment, headers=self.admins["06175"], json=change).status_code, 404)
        self.assertEqual(self.api.patch(assignment, headers=headers, json=change).status_code, 403)
        self.assertEqual(self.api.get("/api/admin/academics/departments", headers=headers).status_code, 403)
        question = "When does course registration close?"
        for key in ("department", "academic_year"):
            self.assertEqual(self.api.post("/api/student/query", headers=headers,
                                           json={"question": question, key: "IT"}).status_code, 422)
        own = self.post_pdf("aiml", year="FE", day=4).json()
        sibling = self.post_pdf("Data Science", day=5).json()
        general = self.post_pdf("General", day=6).json()
        foreign = self.post_pdf("General", college="06175", day=7).json()
        self.assertEqual(general["academic_year"], "FE")
        self.assertEqual(own["department"], "AIML")
        def read(doc):
            return self.api.get("/api/student/pdf/registration.pdf", params={"doc_id": doc["doc_id"]},
                                headers=headers).status_code
        self.assertEqual([read(d) for d in (own, sibling, general, foreign)], [404, 404, 200, 404])
        self.api.patch(assignment, headers=self.admins["06146"], json=change).raise_for_status()
        self.assertEqual([read(d) for d in (own, sibling, general, foreign)], [200, 404, 404, 404])
        results = rag.retrieve_sources(question, "06146", "AIML")
        self.assertEqual({(r.metadata["department"], r.metadata["academic_year"]) for r in results},
                         {("AIML", "FE")})
        result = rag.retrieve_sources(question, "06146", "General")
        self.assertEqual([d.metadata["doc_id"] for d in result], [general["doc_id"]])
        # Even a faulty vector lookup cannot send another department's text to Groq.
        wrong = rag.Document(page_content="Disallowed", metadata={**sibling, "page_number": 2})
        with patch.object(rag, "retrieve_sources", return_value=[wrong, *result, *results]), \
                patch.object(rag, "generate_answer", return_value=("OK", [])) as generate:
            res = self.api.post("/api/student/query", headers=headers, json={"question": question})
            self.assertEqual(generate.call_args.args[1], results)
            session = json.loads(res.text.strip().split("\n\n")[-1][6:])["session_id"]
        self.api.patch(assignment, headers=self.admins["06146"], json={"department": "Data Science"}).raise_for_status()
        self.assertEqual([read(d) for d in (own, sibling, general, foreign)], [404, 200, 404, 404])
        self.assertEqual(self.api.get("/api/student/sessions", headers=headers).json(), [])
        self.assertEqual(self.api.post("/api/student/query", headers=headers, json={
            "question": question, "session_id": session,
        }).status_code, 404)
        self.db.students.update_one({"_id": user["_id"]}, {"$unset": {"department": ""}})
        self.assertEqual(self.api.post("/api/student/query", headers=headers, json={"question": question}).status_code, 403)
