"""Step 1: show one photo to a model on your own computer, and ask."""
import base64
from pathlib import Path

from langchain_ollama import ChatOllama

model = ChatOllama(model="qwen3.5:4b-q4_K_M", temperature=0, reasoning=False)
photo = base64.b64encode(Path("receipts/IMG_2103.jpg").read_bytes()).decode()

answer = model.invoke([{"role": "user", "content": [
    {"type": "text", "text": "Which shop is this, and how much was paid in total?"},
    {"type": "image", "base64": photo, "mime_type": "image/jpeg"},
]}])
print(answer.content)
