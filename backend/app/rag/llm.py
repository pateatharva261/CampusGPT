
from langchain_groq import ChatGroq
from dotenv import load_dotenv
import os

load_dotenv()

MODEL_NAME = "openai/gpt-oss-120b"


def get_llm():
    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise ValueError("GROQ_API_KEY not found in environment.")

    llm = ChatGroq(
        model=MODEL_NAME,
        temperature=0.2,
        max_tokens=1024,
        api_key=api_key
    )

    return llm
