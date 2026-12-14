"""Explicit preferences only. Local persistent LangGraph Store; no candidate data."""
import os, re
from pathlib import Path
from .models import COUNTRIES

CURRENCIES=set(COUNTRIES.values())
ARRANGEMENTS={'remote','hybrid','on-site'}
SENIORITIES={'intern','junior','mid','senior','staff','lead','principal'}

def memory_command(text):
    t=text.strip()
    if re.fullmatch(r'(?:forget|reset|clear)(?: my)? (?:saved )?preferences[.!]?',t,re.I): return ('reset',None)
    m=re.fullmatch(r'(?:please )?(?:remember|always (?:use|show))\s+(?:my (?:preferred )?currency (?:is|as)\s+|(?:salaries )?in\s+|currency\s+)?([A-Z]{3})(?:\s+(?:per annum|annually|and annual LPA))?[.!]?',t,re.I)
    if m and m[1].upper() in CURRENCIES: return ('save',m[1].upper())
    m_arr=re.fullmatch(r'(?:please )?(?:remember|always (?:use|prefer))\s+(?:my (?:preferred )?)?(?:work\s*mode|arrangement)\s+(?:is\s+|as\s+)?(remote|hybrid|on-?site)[.!]?',t,re.I)
    if m_arr:
        val='on-site' if m_arr[1].lower() in ('onsite','on-site') else m_arr[1].lower()
        return ('save_pref',('arrangement',val))
    m_sen=re.fullmatch(r'(?:please )?(?:remember|always (?:use|prefer))\s+(?:my (?:preferred )?)?seniority\s+(?:is\s+|as\s+|level\s+)?(intern|junior|mid|senior|staff|lead|principal)[.!]?',t,re.I)
    if m_sen: return ('save_pref',('seniority',m_sen[1].lower()))
    return None

class Preferences:
    def __init__(self,store,user_id):
        self.store=store; self.namespace=('users',user_id,'preferences')
    def get(self):
        item=self.store.get(self.namespace,'format')
        raw=item.value if item else {}
        return self.validated(raw)

    @staticmethod
    def validated(raw):
        if not isinstance(raw, dict):
            return {}
        raw = {k: v for k, v in raw.items() if isinstance(v, str)}
        out={}
        if raw.get('currency') in CURRENCIES: out['currency']=raw['currency']
        if raw.get('arrangement') in ARRANGEMENTS: out['arrangement']=raw['arrangement']
        if raw.get('seniority') in SENIORITIES: out['seniority']=raw['seniority']
        return out
    def apply(self,command):
        action,value=command
        if action=='reset':
            self.store.delete(self.namespace,'format'); return 'Saved preferences cleared.'
        if action=='delete':
            current=self.get()
            if value not in current: return 'Preference was not set.'
            current.pop(value,None)
            if current: self.store.put(self.namespace,'format',current)
            else: self.store.delete(self.namespace,'format')
            return f'Cleared saved {value} preference.'
        if action=='save':
            if value not in CURRENCIES: raise ValueError('Unsupported preference.')
            current=self.get(); current['currency']=value
            self.store.put(self.namespace,'format',current)
            return f'Preferred currency saved: {value}. I will use native market currency if reliable conversion is unavailable.'
        if action=='save_pref' and isinstance(value,tuple) and len(value)==2:
            k,v=value
            valid=(k=='currency' and v in CURRENCIES) or (k=='arrangement' and v in ARRANGEMENTS) or (k=='seniority' and v in SENIORITIES)
            if not valid: raise ValueError('Unsupported preference.')
            current=self.get(); current[k]=v
            self.store.put(self.namespace,'format',current)
            return f'Preferred {k} saved: {v}.'
        raise ValueError('Unsupported preference.')

def open_store(stack, *, persistent=None):
    # Localhost single-user default. Public/shared deployments must turn persistence off;
    # they receive an isolated in-memory store instead of sharing a local profile.
    from langgraph.store.memory import InMemoryStore
    if persistent is None: persistent=os.getenv('SCOUT_PERSIST_PREFERENCES','true').lower()=='true'
    if not persistent:
        return InMemoryStore()
    import sqlite3
    from langgraph.store.sqlite import SqliteStore
    try:
        folder=Path.home()/'.talent-scout-studio'; folder.mkdir(mode=0o700,exist_ok=True)
        store=stack.enter_context(SqliteStore.from_conn_string(str(folder/'preferences.sqlite')))
        store.setup()
        return store
    except (OSError, sqlite3.Error):
        return InMemoryStore()
