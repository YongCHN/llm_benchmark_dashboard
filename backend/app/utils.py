from __future__ import annotations

import math
import random
import string
from typing import Any, Dict


def render_template(data: Any, values: Dict[str, Any]) -> Any:
    """Recursively replace {{placeholders}} inside dictionaries, lists, and strings."""

    if isinstance(data, str):
        rendered = data
        for key, value in values.items():
            rendered = rendered.replace(f"{{{{{key}}}}}", str(value))
        return rendered
    if isinstance(data, dict):
        return {key: render_template(value, values) for key, value in data.items()}
    if isinstance(data, list):
        return [render_template(item, values) for item in data]
    return data


def approximate_tokens(text: str) -> int:
    """Estimate token counts using a simple heuristic."""

    if not text:
        return 0
    # average of four characters per token is a reasonable approximation
    return max(1, math.ceil(len(text) / 4))


def generate_prompt(token_target: int, template: str) -> str:
    words = template.split()
    if not words:
        words = ["benchmark", "token"]
    repeated: list[str] = []
    idx = 0
    while len(repeated) < token_target:
        repeated.append(words[idx % len(words)])
        idx += 1
    prompt = " ".join(repeated[:token_target])
    return prompt


def random_payload(token_target: int) -> str:
    """Generate a randomized payload string with roughly the specified token count."""

    tokens = []
    for _ in range(token_target):
        token = "".join(random.choices(string.ascii_lowercase, k=4))
        tokens.append(token)
    return " ".join(tokens)
