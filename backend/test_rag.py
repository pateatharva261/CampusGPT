
from app.rag.embeddings import get_embedding_model
from app.rag.retriever import create_retriever
from app.rag.llm import get_llm
from app.rag.rag_chain import generate_answer


# Initialize components
embedding_model = get_embedding_model()
retriever = create_retriever(embedding_model, k=4)
llm = get_llm()

# Ask a question
question = "What is the minimum attendance requirement?"

# Generate RAG answer
result = generate_answer(question, retriever, llm)

print("\n========== CAMPUSGPT ANSWER ==========")
print(result["answer"])

print("\n========== SOURCE DOCUMENTS ==========")

for source in result["sources"]:
    print(
        f"Document: {source['document']} | "
        f"Page: {source['page']}"
    )
