import logging

from llama_index.core import PromptTemplate, Settings
from llama_index.core.indices.query.query_transform import HyDEQueryTransform

from .config import RagConfig

logger = logging.getLogger(__name__)

STEPBACK_TMPL = (
    "你是世界知识专家。请把下面这个问题改写成一个更通用、更容易回答的后退一步问题，"
    "只输出改写后的问题本身。\n原始问题：{query}\n后退一步问题："
)


def transform_query(query: str, cfg: RagConfig) -> str:
    if cfg.query_transform == "hyde":
        try:
            qb = HyDEQueryTransform(include_original=True).run(query)
            strs = getattr(qb, "custom_embedding_strs", None) or []
            if len(strs) >= 2:
                return strs[0] + " " + strs[1]
            return query + " " + qb.query_str
        except Exception as e:
            logger.warning("hyde transform failed, use raw query: %s", e)
            return query
    if cfg.query_transform == "stepback":
        try:
            stepback = Settings.llm.predict(PromptTemplate(STEPBACK_TMPL), query=query)
            return str(stepback) + " " + query
        except Exception as e:
            logger.warning("stepback transform failed, use raw query: %s", e)
            return query
    return query
