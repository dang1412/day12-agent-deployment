"""
OpenAI LLM — gọi API thật qua thư viện openai.
Cần set OPENAI_API_KEY trong environment variables.
"""
import os
from openai import OpenAI

_client = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY is not set in environment variables.")
        _client = OpenAI(api_key=api_key)
    return _client


def ask(question: str, model: str = None) -> str:
    """
    Gọi OpenAI ChatCompletion và trả về nội dung câu trả lời.
    """
    model = model or os.getenv("LLM_MODEL", "gpt-4o-mini")
    client = _get_client()
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": question}],
    )
    return response.choices[0].message.content


def ask_stream(question: str, model: str = None):
    """
    Streaming response — yield từng text chunk từ OpenAI.
    """
    model = model or os.getenv("LLM_MODEL", "gpt-4o-mini")
    client = _get_client()
    stream = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": question}],
        stream=True,
    )
    for chunk in stream:
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta
