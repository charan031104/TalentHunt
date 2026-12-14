"""Provider setup and one thread per run. Never log raw provider errors."""
import os
import logging
from uuid import uuid4
from contextlib import ExitStack
from .memory import open_store, Preferences
from dotenv import load_dotenv
from .providers import create_model, selection, ConfigurationError
from langgraph.types import Command
from .graph import build_graph
from .jobs import Adzuna

class Run:
    def __init__(self, target=50, provider=None, store=None, user_id="local-owner"):
        load_dotenv()
        # Adzuna credentials are query parameters; suppress verbose HTTP client logging.
        for name in ("httpx", "httpcore", "openai", "google.genai", "groq", "langchain", "langsmith"):
            logging.getLogger(name).setLevel(logging.CRITICAL)
        # Disable optional external LangSmith tracing for this evaluation app.
        os.environ["LANGSMITH_TRACING"]="false"
        os.environ["LANGCHAIN_TRACING_V2"]="false"
        self.provider, _, self.model_name = selection(provider)
        if not os.getenv('ADZUNA_APP_ID') or not os.getenv('ADZUNA_APP_KEY'):
            raise ConfigurationError('Set ADZUNA_APP_ID and ADZUNA_APP_KEY in .env.')
        self.model=create_model(self.provider)
        self.jobs=Adzuna(os.getenv('ADZUNA_APP_ID'),os.getenv('ADZUNA_APP_KEY'))
        self.stack=ExitStack()
        try:
            self.store=store if store is not None else open_store(self.stack)
            self.preferences=Preferences(self.store,user_id)
            self.graph=build_graph(self.model,self.jobs,target=target,store=self.store)
        except Exception:
            self.jobs.close(); self.stack.close()
            raise
        self.config={'configurable':{'thread_id':uuid4().hex},'recursion_limit':100,'max_concurrency':2}
        self.started=False; self.paused=False
    def start(self, text, approve=False):
        if self.started: raise ValueError('Start a new Run for a new request.')
        if not text.strip() or len(text)>2000: raise ValueError('Enter a request of 1–2,000 characters.')
        self.started=True
        return self._invoke({'raw':text.strip(),'approve_plan':approve,'qa':[],'preferences':self.preferences.get()})
    def restore_pause(self, kind, saved):
        """Recreate a human interrupt without replaying model or jobs calls."""
        from .models import Request, Plan
        if self.started or kind not in ("clarification", "approval"):
            raise ValueError("Invalid saved pause")
        request = Request.model_validate(saved["request"])
        state = dict(raw=saved["raw"], request=request.model_dump(), qa=saved.get("qa", []),
                     preferences=Preferences.validated(saved.get("preferences")),
                     approve_plan=True, as_of=saved["as_of"], source="The Adzuna API")
        if kind == "approval":
            state.update(plan=Plan.model_validate(saved["plan"]).model_dump(),
                         warnings=saved.get("warnings", []), retries=0, postings=[],
                         judgments={}, searches=[], analysed_batches=0, approval_confirmed=False,
                         approval_attempts=saved.get("approval_attempts", 0), questions=[])
            node = "plan"
        else:
            state["questions"] = saved["questions"]
            if not state["questions"] or len(state["qa"]) >= 4:
                raise ValueError("Invalid clarification")
            node = "intake"
        self.graph.update_state(self.config, state, as_node=node)
        self.started = True
        return self._invoke(None)

    def resume(self, answer):
        if not self.paused: raise ValueError('No pending interruption.')
        if isinstance(answer, dict):
            if not answer: raise ValueError('Provide at least one field to update.')
            return self._invoke(Command(resume=answer))
        if not isinstance(answer, str) or not answer.strip() or len(answer)>2000: raise ValueError('Enter an answer of 1–2,000 characters.')
        return self._invoke(Command(resume=answer.strip()))
    def _invoke(self, value):
        output=self.graph.invoke(value,self.config)
        self.paused=bool(output.get('__interrupt__'))
        if 'brief' in output:
            output['brief']['run_notes']['llm_provider']=self.provider
            output['brief']['run_notes']['llm_model']=self.model_name
        return output
    def close(self):
        self.jobs.close(); self.stack.close()
