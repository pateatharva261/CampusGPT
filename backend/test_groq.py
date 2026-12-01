
from app.rag.llm import get_llm

llm = get_llm()

response = llm.invoke(
    "Explain what a university attendance policy is in simple language."
)

print("\n========== GROQ LLM RESPONSE ==========")
print(response.content)

print("\nGroq connection successful!")
