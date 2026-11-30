"""Ejecutar dentro del backend con una consulta ficticia y sin persistir su contenido."""
import httpx

from app.config import get_settings


settings = get_settings()
with httpx.Client(base_url=settings.ollama_url, timeout=90, trust_env=False) as client:
    embedding = client.post(
        "/api/embed", json={"model": settings.ollama_embed_model, "input": "Las plantas aprovechan la luz."}
    )
    embedding.raise_for_status()
    vector = embedding.json()["embeddings"][0]
    assert len(vector) > 1 and any(value != 0 for value in vector)
    print(f"Embedding local comprobado ({len(vector)} dimensiones).")

    chat = client.post(
        "/api/chat",
        json={
            "model": settings.ollama_chat_model,
            "messages": [
                {"role": "user", "content": "Formula una pregunta en español sobre cómo estudian las plantas."},
            ],
            "stream": False,
            "think": False,
            "options": {"num_ctx": 4096, "num_predict": 32},
        },
    )
    chat.raise_for_status()
    result = chat.json()
    assert result["done"] and result["message"]["content"].strip()
    print("Generación local comprobada.")
