import types
import pytest
from scout import providers

@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ['LLM_PROVIDER','GOOGLE_API_KEY','GROQ_API_KEY','OPENAI_API_KEY','GEMINI_MODEL','GROQ_MODEL','OLLAMA_MODEL','OPENAI_MODEL']:
        monkeypatch.delenv(name,raising=False)

def test_default_is_gemini_and_missing_key_is_safe(monkeypatch):
    assert providers.selection()[0]=='gemini'
    monkeypatch.setenv('OPENAI_API_KEY','do-not-use-me')
    with pytest.raises(providers.ConfigurationError,match='GOOGLE_API_KEY') as error:
        providers.create_model()
    assert 'do-not-use-me' not in str(error.value)

@pytest.mark.parametrize('provider',list(providers.PROVIDERS))
def test_provider_constructor_dispatch(monkeypatch,provider):
    spec=providers.PROVIDERS[provider]; calls=[]
    def fake(**kwargs): calls.append(kwargs); return object()
    def import_module(name):
        assert name==spec.module
        return types.SimpleNamespace(**{spec.class_name:fake})
    monkeypatch.setattr(providers,'import_module',import_module)
    if spec.key: monkeypatch.setenv(spec.key,'test-placeholder')
    monkeypatch.setenv(f'{provider.upper()}_MODEL','chosen-model')
    providers.create_model(provider)
    assert len(calls)==1 and calls[0]['model']=='chosen-model'
    if provider=='ollama': assert calls[0]['base_url']=='http://127.0.0.1:11434'
    elif provider=='gemini': assert calls[0]['vertexai'] is False and calls[0]['google_api_key']=='test-placeholder'
    else: assert calls[0]['api_key']=='test-placeholder'

def test_unknown_provider_rejected():
    with pytest.raises(providers.ConfigurationError): providers.create_model('arbitrary-module')

def test_constructor_error_does_not_leak_secret(monkeypatch):
    monkeypatch.setenv('GOOGLE_API_KEY','sensitive-key')
    def fake(**kwargs): raise RuntimeError('sensitive-key')
    monkeypatch.setattr(providers,'import_module',lambda _: types.SimpleNamespace(ChatGoogleGenerativeAI=fake))
    with pytest.raises(providers.ConfigurationError) as error: providers.create_model()
    assert 'sensitive-key' not in str(error.value)

def test_gemini_vertexai_opt_in(monkeypatch):
    calls=[]
    monkeypatch.setenv('GOOGLE_API_KEY','AQ.fake-key')
    monkeypatch.setattr(providers,'import_module',lambda _: types.SimpleNamespace(ChatGoogleGenerativeAI=lambda **kw: calls.append(kw) or object()))
    providers.create_model('gemini')
    monkeypatch.setenv('GEMINI_VERTEXAI','true')
    providers.create_model('gemini')
    assert calls[0]['vertexai'] is False and calls[1]['vertexai'] is True
