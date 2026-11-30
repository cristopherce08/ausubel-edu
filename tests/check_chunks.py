"""Ejecutar dentro del backend con la configuración real de fragmentación."""
from app.config import get_settings
from app.curriculum.documents import estimated_tokens, fragment_blocks


settings = get_settings()
paragraphs = [
    {
        "reference": f"bloque {index}",
        "text": " ".join(f"concepto{index}x{word}" for word in range(180)),
    }
    for index in range(1, 8)
]
chunks = fragment_blocks(paragraphs, settings.rag_chunk_tokens, settings.rag_overlap_tokens)
counts = [estimated_tokens(chunk.content) for chunk in chunks]
assert len(chunks) > 2
assert max(counts) <= settings.rag_chunk_tokens + 4
assert chunks[0].reference.startswith("bloque 1")
assert chunks[-1].reference.endswith("bloque 7")
if settings.rag_overlap_tokens >= 16:
    left, right = chunks[0].content.split(), chunks[1].content.split()
    assert any(left[-size:] == right[:size] for size in range(4, settings.rag_overlap_tokens + 1))
print(f"{len(chunks)} fragmentos, máximo de {max(counts)} tokens estimados y referencias verificadas.")
