
from langchain_core.prompts import ChatPromptTemplate


PROMPT_TEMPLATE = """
You are CampusGPT, a university knowledge assistant.

Answer the student's question using ONLY the provided context.

Rules:
1. Do not use outside knowledge.
2. Do not invent university rules, percentages, dates, or requirements.
3. If the answer is not available in the context, clearly say:
   "This information is not available in the uploaded documents."
4. Give a simple and clear answer.
5. Cite the source document and page number for factual statements.
6. If multiple sources support the answer, mention all relevant sources.

Context:
{context}

Student Question:
{question}

Answer:
"""


def generate_answer(question, retriever, llm):

    if not question.strip():
        raise ValueError("Question cannot be empty.")

    # Retrieve relevant document chunks
    documents = retriever.invoke(question)

    if not documents:
        return {
            "answer": "This information is not available in the uploaded documents.",
            "sources": []
        }

    # Prepare context with source information
    context_parts = []
    sources = []

    for document in documents:

        source = document.metadata.get("source", "Unknown document")
        page = document.metadata.get("page_number", "Unknown")

        context_parts.append(
            f"Source: {source}\n"
            f"Page: {page}\n"
            f"Content: {document.page_content}"
        )

        source_info = {
            "document": source,
            "page": page
        }

        if source_info not in sources:
            sources.append(source_info)

    context = "\n\n".join(context_parts)

    # Create prompt
    prompt = ChatPromptTemplate.from_template(PROMPT_TEMPLATE)

    messages = prompt.format_messages(
        context=context,
        question=question
    )

    # Generate answer using Groq
    response = llm.invoke(messages)

    return {
        "answer": response.content,
        "sources": sources
    }
