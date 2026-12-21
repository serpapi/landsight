"""Where landsight keeps things: one folder, yours, overridable with LANDSIGHT_HOME."""

import json
import os
from pathlib import Path

HOME = Path(os.environ.get("LANDSIGHT_HOME", "~/.landsight")).expanduser()
CACHE, CONFIG, DB = HOME / "cache", HOME / "config.json", HOME / "landsight.db"


def config():
    try:
        return json.loads(CONFIG.read_text())
    except FileNotFoundError:
        return {}


def save_config(**kv):
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = json.dumps({**config(), **kv}, indent=1)
    with os.fdopen(os.open(CONFIG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(data)
    CONFIG.chmod(0o600)


def serpapi_key():
    return os.environ.get("SERPAPI_KEY") or os.environ.get("SERPAPI_API_KEY") or config().get("serpapi_key")


def with_scheme(url):
    """OLLAMA_HOST is often set as 'host:port', the way Ollama's own server reads it."""
    url = url.strip()
    return url if "://" in url else "http://" + url.replace("0.0.0.0", "127.0.0.1")


def lookup_limits():
    """Paid searches a search may spend on full postings and on company ratings."""
    c = config()
    return {"full_text": int(c.get("full_text_limit", 25)), "companies": int(c.get("company_limit", 30)), "auto_grade": int(c.get("auto_grade", 60))}


def grade_batch():
    """How many listings one grading run takes, best first: the auto-grade setting, or 60 when that is off. Each snippet or LinkedIn listing in it may cost a search."""
    return lookup_limits()["auto_grade"] or 60


def llm_settings(c=None):
    """Which model grades listings: Anthropic with a key, or a local Ollama. `c` is the saved config, or what the setup form would save."""
    c = config() if c is None else c
    return {
        "provider": os.environ.get("LANDSIGHT_LLM") or c.get("llm_provider") or ("anthropic" if os.environ.get("ANTHROPIC_API_KEY") or c.get("anthropic_key") else "ollama"),
        "anthropic_key": os.environ.get("ANTHROPIC_API_KEY") or c.get("anthropic_key"),
        "anthropic_base_url": os.environ.get("ANTHROPIC_BASE_URL") or c.get("anthropic_base_url"),
        "anthropic_model": c.get("anthropic_model") or "claude-sonnet-5-5",
        "ollama_url": with_scheme(os.environ.get("OLLAMA_HOST") or c.get("ollama_url") or "http://127.0.0.1:11434"),
        "ollama_model": c.get("ollama_model") or "qwen3:30b-a3b-instruct-2507-q4_K_M",
    }
