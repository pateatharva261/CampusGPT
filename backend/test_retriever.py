
from app.rag.embeddings import get_embedding_model
from app.rag.retriever import (
    create_retriever,
    search_documents
)


# STEP 1: Load embedding model
embedding_model = get_embedding_model()

# STEP 2: Connect to existing ChromaDB
retriever = create_retriever(
    embedding_model,
    k=4
)

# STEP 3: Ask a question
question = "What are the examination registration requirements?"

# STEP 4: Retrieve relevant chunks
results = search_documents(
    retriever,
    question
)

print("\nSemantic search completed successfully!")
