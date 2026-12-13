import pytest
pytest.importorskip('langgraph.store.sqlite')
from langgraph.store.sqlite import SqliteStore
from scout.memory import Preferences

def test_persistent_store_reopen(tmp_path):
    path=str(tmp_path/'prefs.sqlite')
    with SqliteStore.from_conn_string(path) as store:
        store.setup(); Preferences(store,'a').apply(('save','INR'))
    with SqliteStore.from_conn_string(path) as store:
        store.setup(); assert Preferences(store,'a').get()=={'currency':'INR'}; assert Preferences(store,'b').get()=={}
        Preferences(store,'a').apply(('reset',None)); assert Preferences(store,'a').get()=={}
