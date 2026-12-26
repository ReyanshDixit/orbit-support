import os
from dataclasses import dataclass

import httpx

CONTRIBUTOR_MODELS = {
    "stealth/glyph-cluster",
    "reflection/beam-contributor",
}
FREE_MARKERS = (":free", "flint-v1.1")


@dataclass(frozen=True)
class Candidate:
    provider: str
    base_url: str
    api_key: str
    model: str
    zdr: bool
    allows_training: bool


def privacy_for(model):
    lowered = model.lower()
    if model in CONTRIBUTOR_MODELS or any(marker in lowered for marker in FREE_MARKERS):
        return False, True
    return True, False


def split_models(value, fallback):
    raw = value if value else fallback
    return [item.strip() for item in raw.split(",") if item.strip()]


def catalog():
    ollama = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    if not ollama.endswith("/v1"):
        ollama = ollama + "/v1"
    entries = [
        (
            "nvidia",
            os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1"),
            os.getenv("NVIDIA_API_KEY", ""),
            split_models(os.getenv("NVIDIA_MODEL"), "meta/llama-3.1-8b-instruct"),
            True,
        ),
        (
            "mistral",
            os.getenv("MISTRAL_BASE_URL", "https://api.mistral.ai/v1"),
            os.getenv("MISTRAL_API_KEY", ""),
            split_models(os.getenv("MISTRAL_MODEL"), "mistral-small-latest"),
            True,
        ),
        (
            "openrouter",
            os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
            os.getenv("OPENROUTER_API_KEY", ""),
            split_models(
                os.getenv("OPENROUTER_MODEL"),
                "meta/muse-ember-1.1,recursive/flint-v1.1:free",
            ),
            True,
        ),
        (
            "vercel",
            os.getenv("AI_GATEWAY_BASE_URL", "https://ai-gateway.vercel.sh/v1"),
            os.getenv("AI_GATEWAY_API_KEY", ""),
            split_models(
                os.getenv("AI_GATEWAY_MODEL"),
                "meta/muse-ember-1.1,stealth/glyph-cluster,reflection/beam-contributor",
            ),
            True,
        ),
        (
            "openai",
            os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            os.getenv("OPENAI_API_KEY", ""),
            split_models(os.getenv("OPENAI_MODEL"), "gpt-4o-mini"),
            True,
        ),
        (
            "ollama",
            ollama,
            os.getenv("OLLAMA_API_KEY", "ollama"),
            split_models(os.getenv("ORBIT_MODEL") or os.getenv("OLLAMA_MODEL"), ""),
            False,
        ),
        (
            "custom",
            os.getenv("CUSTOM_AI_BASE_URL", ""),
            os.getenv("CUSTOM_AI_API_KEY", ""),
            split_models(os.getenv("CUSTOM_AI_MODEL"), ""),
            True,
        ),
    ]
    order = [
        item.strip()
        for item in os.getenv(
            "AI_PROVIDER_ORDER",
            "nvidia,mistral,openrouter,vercel,openai,ollama,custom",
        ).split(",")
        if item.strip()
    ]
    ranked = {name: index for index, name in enumerate(order)}
    entries.sort(key=lambda item: ranked.get(item[0], 99))
    candidates = []
    for provider, base, key, models, needs_key in entries:
        if not base or not models:
            continue
        if needs_key and not key:
            continue
        if provider == "ollama" and not models:
            continue
        for model in models:
            zdr, trains = privacy_for(model)
            if provider == "custom":
                zdr = os.getenv("CUSTOM_AI_ZDR", "true").lower() != "false"
                trains = not zdr
            if provider == "ollama":
                zdr, trains = True, False
            candidates.append(
                Candidate(provider, base.rstrip("/"), key, model, zdr, trains)
            )
    return candidates


def allowed(candidate, privacy):
    if privacy == "private":
        return candidate.zdr and not candidate.allows_training
    return True


def describe():
    return [
        {
            "provider": item.provider,
            "model": item.model,
            "zdr": item.zdr,
            "allows_training": item.allows_training,
            "base_url": item.base_url,
        }
        for item in catalog()
    ]


def complete(messages, privacy="public"):
    errors = []
    for candidate in catalog():
        if not allowed(candidate, privacy):
            continue
        try:
            headers = {"Content-Type": "application/json"}
            if candidate.api_key:
                headers["Authorization"] = f"Bearer {candidate.api_key}"
            response = httpx.post(
                candidate.base_url + "/chat/completions",
                headers=headers,
                json={
                    "model": candidate.model,
                    "messages": messages,
                    "temperature": 0.1,
                    "stream": False,
                },
                timeout=25,
                trust_env=False,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            if isinstance(content, str) and content.strip():
                return {
                    "text": content.strip(),
                    "provider": candidate.provider,
                    "model": candidate.model,
                    "zdr": candidate.zdr,
                    "allows_training": candidate.allows_training,
                }
        except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError) as exc:
            errors.append(f"{candidate.provider}:{candidate.model}:{exc.__class__.__name__}")
            continue
    return None


def guardrail(db, workspace):
    if not workspace:
        return True
    row = db.execute(
        """
        UPDATE workspaces
        SET ai_request_count = ai_request_count + 1
        WHERE slug=%s AND ai_request_count < ai_request_limit
        RETURNING ai_request_count, ai_request_limit
        """,
        (workspace,),
    ).fetchone()
    return bool(row)
