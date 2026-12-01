
from app.rag.embeddings import get_embedding_model
from app.rag.retriever import create_retriever

embedding_model = get_embedding_model()

retriever = create_retriever(
    embedding_model=embedding_model,
    k=10,
    university_id="DEMO_UNI",
    college_id="DEMO_COLLEGE",
    department_id="DEMO_DEPT",
    category="Attendance",
    academic_year="2026-2027"
)

question = "What are the attendance guidelines?"

results = retriever.invoke(question)

print("\n========== CATEGORY FILTER TEST ==========")
print("Category: Attendance")
print("Academic Year: 2026-2027")
print("Retrieved chunks:", len(results))

success = True

for index, doc in enumerate(results):
    metadata = doc.metadata

    print(f"\nResult {index + 1}")
    print("Category:", metadata.get("category"))
    print("Academic Year:", metadata.get("academic_year"))
    print("University:", metadata.get("university_id"))

    if (
        metadata.get("category") != "Attendance"
        or metadata.get("academic_year") != "2026-2027"
        or metadata.get("university_id") != "DEMO_UNI"
    ):
        success = False

if success:
    print("\nSUCCESS: Category and academic year filtering works!")
else:
    print("\nFAILED: Incorrect document retrieved!")
