import logging
from functools import lru_cache
from typing import Optional

from langchain_core.prompts import BasePromptTemplate

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


@lru_cache(maxsize=32)
def _pull_prompt(full_name: str) -> Optional[BasePromptTemplate]:
    try:
        from langchain import hub
        prompt = hub.pull(full_name)
        logger.info("Pulled prompt from LangSmith Hub: %s", full_name)
        return prompt
    except Exception as e:
        logger.warning("Failed to pull prompt '%s' from Hub: %s", full_name, e)
        return None


def get_prompt(name: str, fallback: Optional[BasePromptTemplate] = None) -> Optional[BasePromptTemplate]:
    if not settings.langsmith_hub_owner:
        return fallback

    full_name = f"{settings.langsmith_hub_owner}/{name}"
    prompt = _pull_prompt(full_name)
    if prompt is None:
        logger.info("Using fallback prompt for '%s'", name)
        return fallback
    return prompt
