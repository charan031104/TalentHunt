"""Browser-owned chat snapshots. No credentials, provider clients or pickled objects."""
from typing import Literal
from pydantic import BaseModel, Field
from .models import Brief, Plan, Request, Posting


class Message(BaseModel):
    role: Literal["user", "assistant"]
    text: str


class Chat(BaseModel):
    id: str = Field(pattern="^[0-9a-f]{32}$")
    title: str
    messages: list[Message] = Field(min_length=1)
    revisions: list[Brief] = Field(default_factory=list, max_length=10)
    result: dict
    pause: Literal["approval", "clarification", ""] = ""


def snapshot(state):
    result = state.result or {}
    pause = result.get("__interrupt__")
    fields = ("raw", "request", "plan", "qa", "preferences", "questions", "warnings",
              "approval_attempts", "as_of", "source", "brief", "postings", "judgments",
              "searches", "retries", "fx", "cancelled")
    req = result.get("request") or {}
    title = " · ".join(filter(None, (req.get("role"), req.get("location"))))
    if not title:
        title = next((m["text"] for m in state.history if m["role"] == "user"), "Conversation")
    chat = Chat(id=state.chat_id, title=title[:100], messages=state.history,
                result={k: result[k] for k in fields if k in result},
                revisions=state.revisions, pause=pause[0].value["kind"] if pause else "")
    return chat.model_dump(mode="json")


def validate_chat(value):
    chat = Chat.model_validate(value)
    r = chat.result
    if chat.pause:
        Request.model_validate(r["request"])
        if chat.pause == "approval":
            Plan.model_validate(r["plan"])
    elif "brief" in r:
        Brief.model_validate(r["brief"])
        for p in r.get("postings", []):
            Posting.model_validate(p)
    elif not r.get("cancelled"):
        chat.result = {}
    return chat


# Use textContent for all user text. Only the selected chat returns to Streamlit.
SCRIPT = """
export default function({parentElement: root, data, setTriggerValue}) {
    let closed = false, db;
    const panel = root.querySelector(".chats");
    const error = () => {
        if (!closed) panel.textContent = "History unavailable. Check browser storage or export the report.";
    };
    const open = indexedDB.open("talent-scout-history", 1);
    open.onupgradeneeded = () => open.result.createObjectStore("chats", {keyPath:"id"});
    open.onerror = error;
    open.onsuccess = () => {
        db = open.result;
        const tx = db.transaction("chats", "readwrite");
        const store = tx.objectStore("chats");
        tx.onabort = error;
        if (data.save) store.put({...data.save, updated: Date.now()});
        const all = store.getAll();
        all.onsuccess = () => {
            const rows = all.result.sort((a,b) => b.updated - a.updated);
            for (const row of rows.slice(10)) store.delete(row.id);
        };
        tx.oncomplete = () => {
            if (closed) {db.close(); return;}
            const rows = all.result.slice(0,10);
            panel.replaceChildren();
            if (!rows.length) panel.textContent = "Your conversations will appear here.";
            for (const row of rows) {
                const line = document.createElement("div");
                const view = document.createElement("button");
                const remove = document.createElement("button");
                view.textContent = row.title;
                view.title = row.title;
                const meta = document.createElement("small");
                const status = row.pause ? "Waiting for you" : row.result.brief ? "Report ready" : "Chat";
                meta.textContent = status + " · " + new Date(row.updated).toLocaleString();
                view.append(meta);
                view.onclick = () => setTriggerValue("selected",row);
                remove.textContent = "×";
                remove.title = "Delete conversation";
                remove.onclick = () => {
                    if (!confirm("Delete this conversation and its saved reports?")) return;
                    const del = db.transaction("chats", "readwrite");
                    del.objectStore("chats").delete(row.id);
                    del.onabort = error;
                    del.oncomplete = () => {
                        line.remove();
                        if (!panel.childElementCount) panel.textContent = "Your conversations will appear here.";
                        setTriggerValue("removed",row.id);
                    };
                };
                line.append(view,remove);
                panel.append(line);
            }
        };
    };
    return () => { closed = true; if (db) db.close(); };
}
"""

STYLE = """
.chats {font: 14px system-ui; color:#546679}
.chats div {display:flex; border-bottom:1px solid #dce6ed}
.chats button {font:inherit; text-align:left; border:0; background:transparent;
color:#152A3B; padding:9px 5px; cursor:pointer; border-radius:6px; overflow-wrap:anywhere}
.chats button:first-child {flex:1; min-width:0}
.chats button:last-child {font-size:20px; padding:8px}
.chats button:hover {background:#e2f2ef}
.chats small {display:block; color:#546679; margin-top:4px; font-size:11px}
"""
