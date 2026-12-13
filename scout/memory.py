"""Explicit preferences only. Local persistent LangGraph Store; no candidate data."""
import os, re
from pathlib import Path
from .models import COUNTRIES

CURRENCIES=set(COUNTRIES.values())

def memory_command(text):
    if re.fullmatch(r'(?:forget|reset|clear)(?: my)? (?:saved )?preferences[.!]?',text.strip(),re.I): return ('reset',None)
    m=re.fullmatch(r'(?:please )?(?:remember|always (?:use|show))\s+(?:my (?:preferred )?currency (?:is|as)\s+|(?:salaries )?in\s+|currency\s+)?([A-Z]{3})(?:\s+(?:per annum|annually|and annual LPA))?[.!]?',text.strip(),re.I)
    if m and m[1].upper() in CURRENCIES: return ('save',m[1].upper())
    return None

class Preferences:
    def __init__(self,store,user_id):
        self.store=store; self.namespace=('users',user_id,'preferences')
    def get(self):
        item=self.store.get(self.namespace,'format')
        raw=item.value if item else {}
        return {'currency':raw['currency']} if raw.get('currency') in CURRENCIES else {}
    def apply(self,command):
        action,value=command
        if action=='reset':
            self.store.delete(self.namespace,'format'); return 'Saved preferences cleared.'
        if action!='save' or value not in CURRENCIES: raise ValueError('Unsupported preference.')
        self.store.put(self.namespace,'format',{'currency':value})
        return f'Preferred currency saved: {value}. I will use native market currency if reliable conversion is unavailable.'

def open_store(stack, *, persistent=None):
    # Localhost single-user default. Public/shared deployments must turn persistence off;
    # they receive an isolated in-memory store instead of sharing a local profile.
    if persistent is None: persistent=os.getenv('SCOUT_PERSIST_PREFERENCES','true').lower()=='true'
    if not persistent:
        from langgraph.store.memory import InMemoryStore
        return InMemoryStore()
    from langgraph.store.sqlite import SqliteStore
    folder=Path.home()/'.talent-scout-studio'; folder.mkdir(mode=0o700,exist_ok=True)
    store=stack.enter_context(SqliteStore.from_conn_string(str(folder/'preferences.sqlite')))
    store.setup()
    return store
