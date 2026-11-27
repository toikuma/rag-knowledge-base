from llama_index.core import Settings
from llama_index.embeddings.openai import OpenAIEmbedding
from llama_index.llms.openai_like import OpenAILike

from ..config import get_settings


def init_llama_settings():
    s = get_settings()
    Settings.embed_model = OpenAIEmbedding(
        model_name=s.embedding_model,
        api_base=s.embedding_base_url,
        api_key=s.embedding_api_key or "not-required",
        embed_batch_size=16,
    )
    if s.llm_api_key and not s.llm_api_key.startswith("your-"):
        Settings.llm = OpenAILike(
            model=s.llm_model,
            api_base=s.llm_base_url,
            api_key=s.llm_api_key,
            is_chat_model=True,
            temperature=0,
        )
