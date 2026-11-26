import hashlib
import math
import httpx
from .config import get_settings


def _local_embed(text: str, dim: int) -> list[float]:
    vec = [0.0] * dim
    text = text.lower()
    tokens = [text[i:i + 2] for i in range(max(1, len(text) - 1))]
    for token in tokens:
        h = int.from_bytes(hashlib.blake2b(token.encode(), digest_size=8).digest(), "big")
        idx = h % dim
        sign = 1.0 if (h >> 63) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def embed_texts(texts: list[str]) -> list[list[float]]:
    settings = get_settings()
    has_key = bool(settings.embedding_api_key) and not settings.embedding_api_key.startswith("your-")
    custom_url = "api.openai.com" not in settings.embedding_base_url
    if not has_key and not custom_url:
        return [_local_embed(t, settings.embedding_dim) for t in texts]
    headers = {"Authorization": f"Bearer {settings.embedding_api_key}"} if has_key else {}
    vectors = []
    with httpx.Client(timeout=120, trust_env=False) as client:
        for i in range(0, len(texts), 32):
            batch = texts[i:i + 32]
            resp = client.post(
                f"{settings.embedding_base_url.rstrip('/')}/embeddings",
                headers=headers,
                json={"model": settings.embedding_model, "input": batch})
            resp.raise_for_status()
            data = resp.json()["data"]
            vectors.extend([d["embedding"] for d in sorted(data, key=lambda x: x["index"])])
    return vectors


def embed_query(text: str) -> list[float]:
    return embed_texts([text])[0]
