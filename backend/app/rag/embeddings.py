
from langchain_huggingface import HuggingFaceEmbeddings
from typing import List
from langchain_core.documents import Document


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


def get_embedding_model():

    """
    Initialize the Sentence Transformers embedding model.
    """

    embeddings = HuggingFaceEmbeddings(
        model_name=MODEL_NAME,
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True}
    )

    return embeddings


def generate_embeddings(
    chunks: List[Document],
    embedding_model
):

    """
    Convert document chunks into numerical vectors.
    """

    if not chunks:
        raise ValueError("No chunks provided for embedding.")

    texts = [chunk.page_content for chunk in chunks]

    vectors = embedding_model.embed_documents(texts)

    print("\n========== EMBEDDING SUMMARY ==========")

    print("Total text chunks:", len(texts))
    print("Total embeddings:", len(vectors))
    print("Embedding dimensions:", len(vectors[0]))

    print("\nSample embedding:")
    print(vectors[0][:10])

    return vectors
