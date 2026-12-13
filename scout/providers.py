"""Explicit, allowlisted provider selection. No implicit paid fallback."""
import os
from dataclasses import dataclass
from importlib import import_module

@dataclass(frozen=True)
class Provider:
    label: str
    module: str
    class_name: str
    key: str | None
    default_model: str

PROVIDERS = {
    'gemini': Provider('Google Gemini', 'langchain_google_genai', 'ChatGoogleGenerativeAI', 'GOOGLE_API_KEY', 'gemini-3.5-flash-lite'),
    'groq': Provider('Groq', 'langchain_groq', 'ChatGroq', 'GROQ_API_KEY', 'llama-3.3-70b-versatile'),
    'ollama': Provider('Ollama (local)', 'langchain_ollama', 'ChatOllama', None, 'qwen3:8b'),
    'openai': Provider('OpenAI', 'langchain_openai', 'ChatOpenAI', 'OPENAI_API_KEY', 'gpt-4o-mini'),
}

class ConfigurationError(ValueError):
    """Safe, actionable configuration error; never contains credentials."""

def selection(provider=None):
    name = (provider or os.getenv('LLM_PROVIDER') or 'gemini').strip().lower()
    if name not in PROVIDERS:
        raise ConfigurationError('LLM_PROVIDER must be gemini, groq, ollama or openai.')
    spec = PROVIDERS[name]
    model = (os.getenv(f'{name.upper()}_MODEL') or spec.default_model).strip()
    if not model or len(model) > 160:
        raise ConfigurationError('Configure a valid provider model name.')
    return name, spec, model

def create_model(provider=None):
    name, spec, model = selection(provider)
    key = os.getenv(spec.key, '').strip() if spec.key else None
    if spec.key and not key:
        raise ConfigurationError(f'Set {spec.key} in .env before running live research.')
    try:
        cls = getattr(import_module(spec.module), spec.class_name)
    except (ImportError, AttributeError):
        raise ConfigurationError(f'Install the {spec.label} integration from requirements.txt.') from None
    try:
        if name == 'ollama':
            # Fixed local endpoint; never accept a URL from an intake prompt or browser.
            return cls(model=model, temperature=0, base_url='http://127.0.0.1:11434', client_kwargs={'timeout':60})
        if name == 'gemini':
            use_vertex = os.getenv('GEMINI_VERTEXAI', 'false').strip().lower() == 'true'
            return cls(model=model, google_api_key=key, vertexai=use_vertex, temperature=0, timeout=60, max_retries=0)
        return cls(model=model, api_key=key, temperature=0, timeout=60, max_retries=0)
    except Exception:
        raise ConfigurationError(f'Could not initialise {spec.label}. Check the model and installed adapter.') from None
