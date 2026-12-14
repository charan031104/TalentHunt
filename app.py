"""Talent Scout Studio — live conversational research."""
import json
from contextlib import ExitStack
from uuid import uuid4
from collections import Counter
from copy import deepcopy
from pathlib import Path
import streamlit as st
import plotly.graph_objects as go
from dotenv import load_dotenv
from scout.bullets import bullets, points
from scout.models import Brief
from scout.analysis import markdown
from scout.dashboard import dashboard_data, safe_url
from scout.providers import ConfigurationError
from scout.memory import open_store, Preferences, memory_command
from scout.refinement import parse_followup, filter_report, rewrite_report, explain_report
from scout.export import pdf_bytes
from scout.conversation import initial_history, agent_reply, normalize_approval

st.set_page_config(page_title='Talent Scout Studio', page_icon='◈', layout='wide',initial_sidebar_state='expanded')
load_dotenv()
ROOT = Path(__file__).resolve().parent
TEAL, INK, MUTED, BLUE = '#087F79', '#152A3B', '#607588', '#6787B5'
# Static, developer-owned markup only. Never interpolate model or API content into HTML.
st.markdown('''<style>
.block-container {max-width: 1330px; padding-top: 2.2rem; padding-bottom: 3rem;}
[data-testid="stAppViewContainer"] {background:#F3F6FA;}
[data-testid="stSidebar"] {background:#EDF3F3; border-right:1px solid #D7E1EA;}
[data-testid="stMetric"] {background:white; border:1px solid #DDE6EC; border-radius:15px; padding:18px 19px; min-height:112px;}
[data-testid="stMetricValue"] {font-size:1.85rem; font-weight:700; letter-spacing:-.045em;}
[data-testid="stMetricLabel"] {color:#607588;}
[data-testid="stVerticalBlockBorderWrapper"] {background:white; border-radius:16px;}
[data-testid="stText"] {white-space:pre-wrap; overflow-wrap:anywhere;}
.stButton button,.stDownloadButton button,.stFormSubmitButton button {border-radius:9px; font-weight:600; min-height:43px;}
[data-testid="stTabs"] button {font-weight:600;}
.studio-hero {padding:14px 22px; border-radius:14px; background:linear-gradient(118deg,#102D3D 5%,#13565C 75%,#0A817A); color:#fff; margin-bottom:10px; position:relative; overflow:hidden;}
.studio-hero:after {content:""; position:absolute; width:130px;height:130px; right: -30px; top:-45px; border:1px solid #ffffff35; border-radius:50%; box-shadow:0 0 0 18px #ffffff0d,0 0 0 36px #ffffff0b; pointer-events:none;}
.studio-hero h1 {font-size:clamp(1.2rem,2.4vw,1.55rem);line-height:1.2; color:#fff; letter-spacing:-.035em; margin:4px 0 0; padding:0; max-width:780px;}
.studio-hero p {color:#D7E9EB; font-size:1rem; max-width:690px; margin:0;}
.eyebrow {font-size:.72rem; font-weight:700; letter-spacing:.16em; color:#9DDDD5;}
[data-testid="stChatMessage"] {background:#fff;border:1px solid #DDE6EC;border-radius:15px;padding:14px 15px;}
[data-testid="stChatInput"] {border-radius:15px;}
.chat-kicker {color:#087F79;font-size:.72rem;font-weight:700;letter-spacing:.14em;}
.brand {font-size:1.25rem; font-weight:750; letter-spacing:-.04em; color:#152A3B;}
.workflow {display:flex;flex-wrap:wrap; gap:8px; margin:0 0 10px;}
.workflow span {flex:1;min-width:95px;background:#fff;border:1px solid #DDE6EC;padding:10px 12px;border-radius:10px;color:#607588;font-size:.79rem;font-weight:650;}
.workflow .done {background:#E2F2EF;border-color:#ACD9D0;color:#086961;}
.workflow .active {background:#152A3B;border-color:#152A3B;color:#fff;}
@media(max-width:650px){.block-container{padding:1rem}.studio-hero{padding:22px}.workflow span{min-width:75px}}
</style>''', unsafe_allow_html=True)

for k,v in {'run':None,'result':None,'busy_failed':False,'history':initial_history(),'example_request':None,'inline_edit':None,'chat_id':uuid4().hex, 'revisions':[], 'memory_stack':None,'memory_store':None,'memory_user':None}.items():
    if k not in st.session_state: st.session_state[k]=v

def memory():
    if st.session_state.memory_store is None:
        import os
        stack=ExitStack()
        local=st.get_option('server.address') in ('127.0.0.1','localhost','::1')
        persistent=local and os.getenv('SCOUT_PERSIST_PREFERENCES','true').lower()=='true'
        try: store=open_store(stack,persistent=persistent)
        except Exception: stack.close(); raise
        st.session_state.memory_stack=stack; st.session_state.memory_store=store
        from langgraph.store.memory import InMemoryStore
        st.session_state.memory_user='local-owner' if not isinstance(store, InMemoryStore) else uuid4().hex
    return Preferences(st.session_state.memory_store,st.session_state.memory_user)

def reset():
    run = st.session_state.run
    if run:
        run.close()
    st.session_state.update(run=None, result=None, busy_failed=False, history=initial_history(),
                            example_request=None, inline_edit=None, revisions=[], chat_id=uuid4().hex)


def conversation_sidebar():
    from scout.history import SCRIPT, STYLE, snapshot, validate_chat
    state = st.session_state
    st.divider()
    st.caption("RECENT CONVERSATIONS")
    st.caption("Last 10 chats and reports in this browser. Anyone using this profile can reopen them.")
    widget = st.components.v2.component("scout_history", html='<section class="chats"></section>',
                                        css=STYLE, js=SCRIPT)
    save = snapshot(state) if state.pop("save_chat", False) else None
    event = widget(key="saved_chats", data={"save": save, "active": state.chat_id},
                   on_selected_change=lambda: None, on_removed_change=lambda: None)
    if event.removed:
        if event.removed == state.chat_id:
            reset()
        st.rerun()
    if event.selected:
        restored = None
        try:
            chat = validate_chat(event.selected)
            result = chat.result or None
            if chat.pause:
                from scout.runtime import Run
                restored = Run(50, store=memory().store, user_id=state.memory_user)
                result = restored.restore_pause(chat.pause, chat.result)
        except Exception:
            if restored:
                restored.close()
            st.warning("Could not reopen this conversation. Check the app configuration or start new research.")
            return
        reset()
        state.update(chat_id=chat.id, result=result, run=restored,
                     history=[m.model_dump() for m in chat.messages],
                     revisions=[b.model_dump(mode="json") for b in chat.revisions])
        st.rerun()


def set_request(text): st.session_state.example_request=text

def add_message(role, text):
    st.session_state.history.append({'role':role,'text':text})

def render_history(history, *, pending=False, approval=False, pause=None):
    for idx, message in enumerate(history):
        with st.chat_message(message['role']):
            st.text(message['text'])
            if idx == len(history) - 1 and message['role'] == 'assistant' and pending and pause:
                if approval:
                    p = pause['plan']
                    with st.form(key=f'inline_approval_{len(history)}', border=False):
                        titles_in = st.text_input('Edit title variants (comma-separated)', value=', '.join(p['titles']), max_chars=500)
                        col_d, col_t = st.columns(2)
                        days_in = col_d.number_input('Date window (days)', min_value=1, max_value=90, value=int(p['days']), step=1)
                        target_in = col_t.number_input('Target ads', min_value=1, max_value=300, value=int(p['target']), step=10)
                        btn_a, btn_e = st.columns(2)
                        if btn_a.form_submit_button('Approve & run search', type='primary', use_container_width=True):
                            st.session_state.example_request = 'Approve'
                        if btn_e.form_submit_button('Apply edits', use_container_width=True):
                            titles_list = [x.strip()[:120] for x in titles_in.split(',') if x.strip()][:4]
                            st.session_state.inline_edit = {'titles': titles_list, 'days': int(days_in), 'target': int(target_in)}
                else:
                    with st.form(key=f'inline_clarify_{len(history)}', border=False):
                        reply_in = st.text_input('Your answer', placeholder='Type your answer here…', max_chars=2000, label_visibility='collapsed')
                        if st.form_submit_button('Send answer', type='primary', use_container_width=True) and reply_in.strip():
                            st.session_state.example_request = reply_in.strip()

def money(value, currency):
    return 'Not available' if value is None else f'{currency} {value:,.0f}'

def workflow(stage):
    labels=['01  Intake','02  Clarify','03  Plan','04  Fetch','05  Analyse','06  Brief']
    html=''.join(f'<span class="{"done" if i<stage else "active" if i==stage else ""}">{label}</span>' for i,label in enumerate(labels))
    st.markdown('<div class="workflow">'+html+'</div>',unsafe_allow_html=True)

def figure(fig, height=300):
    fig.update_layout(height=height, margin=dict(l=12,r=12,t=16,b=28),paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',font=dict(color=INK,size=12),showlegend=False, hoverlabel=dict(bgcolor='white',font_color=INK))
    fig.update_xaxes(gridcolor='#E4EBF0',zeroline=False)
    fig.update_yaxes(gridcolor='#E4EBF0',zeroline=False)
    st.plotly_chart(fig,use_container_width=True,config={'displayModeBar':False})

def bar(items, label):
    if not items: st.info('No supported evidence available.'); return
    labels,values=zip(*items[:8][::-1]); labels=[x.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;') for x in labels]
    fig=go.Figure(go.Bar(x=values,y=labels,orientation='h',marker_color=TEAL,text=values,textposition='auto',hovertemplate='%{y}: %{x} ads<extra></extra>'))
    fig.update_xaxes(title=label,dtick=1 if max(values)<10 else None,rangemode='tozero'); fig.update_yaxes(showgrid=False)
    figure(fig, max(240,40*len(values)+55))

def report(b):
    notes=b.run_notes; r=b.recommendations; data=dashboard_data(b); n=notes['postings_analysed']; req=notes['request']
    st.subheader('Market intelligence brief')
    st.text(f"{req['role']}  /  {req['location']}")
    st.caption(f"Source: {notes['source']} · As of {notes['as_of']}")
    a,c,d,e=st.columns(4)
    a.metric('Relevant sampled ads',n); c.metric('Annual median',money(r.salary.median,r.salary.currency)); d.metric('Pay disclosure',f"{data['disclosed']/n:.0%}" if n else 'N/A'); e.metric('Hiring outlook',b.hiring_outlook.label)
    st.caption('Sampled ads, not a market census. Salary uses advertised range midpoints; outlook is a demand-only planning proxy.')
    overview,comp,skills,evidence,audit=st.tabs(['Overview','Compensation','Skills & employers','Source evidence','Run audit'])
    with overview:
        left,right=st.columns([1.5,1])
        with left:
            with st.container(border=True):
                st.subheader('Executive summary')
                for line in b.summary: st.text(line)
                st.subheader('Evidence-backed insights')
                for insight in b.insights:
                    st.caption(f'{insight.dimension}  ·  {insight.confidence} confidence  ·  n={insight.postings}')
                    label, items = points(insight.finding)
                    if label:
                        st.text(label)
                    st.text(bullets(items))
                    st.divider()
        with right:
            with st.container(border=True):
                st.subheader('Recommended job ad')
                st.caption('Suggested title'); st.text(r.title)
                st.caption('Annual salary band'); st.text(f'{money(r.salary.p25,r.salary.currency)} – {money(r.salary.p75,r.salary.currency)}' if r.salary.p25 is not None else 'Insufficient evidence')
                st.caption('Lead skills'); st.text(', '.join(r.top_skills) or 'Insufficient evidence')
                st.caption('Outlook rationale'); st.text(b.hiring_outlook.reason)
            with st.container(border=True):
                st.subheader('Posting recency')
                if data['dates']:
                    x,y=zip(*data['dates']); figure(go.Figure(go.Bar(x=x,y=y,marker_color=BLUE,hovertemplate='%{x}: %{y} ads<extra></extra>')),240)
                else: st.info('No valid posting dates available.')
    with comp:
        for note in b.run_notes.get('assumptions', []):
            if note.startswith(('ECB conversion', 'Requested ')):
                st.caption(note)
        x,y,z=st.columns(3); x.metric('25th percentile',money(r.salary.p25,r.salary.currency)); y.metric('Median',money(r.salary.median,r.salary.currency)); z.metric('75th percentile',money(r.salary.p75,r.salary.currency))
        st.caption(f'{r.salary.count} usable annual salary midpoints · {r.salary.currency} · Advertised pay only')
        with st.container(border=True):
            st.subheader('Salary distribution')
            if data['salaries']:
                fig=go.Figure(go.Histogram(x=data['salaries'],marker_color=TEAL,nbinsx=12,hovertemplate='Salary: %{x}<br>Ads: %{y}<extra></extra>')); fig.update_xaxes(title=f'{r.salary.currency} per year'); fig.update_yaxes(title='Ads'); figure(fig,340)
            else: st.info('No usable salary data. No salary estimate has been invented.')
        st.caption('The interquartile band describes sampled advertised range midpoints, not an estimate of individual earnings.')
    with skills:
        x,y=st.columns(2)
        with x:
            with st.container(border=True):
                st.subheader('Most requested skills'); bar(data['skills'],'Unique ads mentioning skill')
                if n: st.dataframe([{'Skill':k,'Postings':v,'Share':f'{v/n:.1%}'} for k,v in data['skills'][:15]],hide_index=True,use_container_width=True)
        with y:
            with st.container(border=True): st.subheader('Top hiring employers'); bar(data['employers'],'Relevant ads')
        st.caption('Skills are counted once per posting; known aliases are merged. Employer counts use named employers only.')
        x,y=st.columns(2)
        for column,field,title in [(x,'required','Explicitly required skills'),(y,'preferred','Explicitly preferred skills')]:
            with column:
                with st.container(border=True):
                    st.subheader(title); counts=Counter(v for e in b.evidence for v in set(e.get(field,[]))); bar(counts.most_common(8),'Unique sampled ads')
        with st.container(border=True):
            st.subheader('Work arrangement'); counts=Counter(e.get('work_mode','unknown') for e in b.evidence)
            if counts: figure(go.Figure(go.Pie(labels=list(counts),values=list(counts.values()),hole=.62,marker_colors=[TEAL,BLUE,'#94A3B8','#CBD5E1'])),280)
            else: st.info('No work arrangement evidence.')
            st.caption('Unknown includes missing or ambiguous work arrangements.')
    with evidence:
        st.subheader('Trace each insight to its sources')
        labels=[f'{i+1}. {v.dimension} · {v.confidence} · {v.postings} ads' for i,v in enumerate(b.insights)]
        chosen=st.selectbox('Filter by insight',['All relevant postings']+labels)
        ids=None if chosen=='All relevant postings' else set(b.insights[labels.index(chosen)].evidence_ids)
        query=st.text_input('Filter title, employer or skill',max_chars=120).casefold()
        rows=[]
        for v in b.evidence:
            if ids is not None and v['id'] not in ids: continue
            if query and query not in ' '.join([v.get('title',''),v.get('company',''),' '.join(v.get('skills',[]))]).casefold(): continue
            rows.append({'Posting ID':v['id'],'Title':v.get('title'),'Employer':v.get('company'),'Location':v.get('location'),'Posted':v.get('created'),'Skills':', '.join(v.get('skills',[])),'Work mode':v.get('work_mode','unknown'),'Annual midpoint':v.get('salary_annual_midpoint'),'Source':safe_url(v.get('url'))})
        st.caption(f'{len(rows)} matching evidence records')
        if rows: st.dataframe(rows,hide_index=True,use_container_width=True,column_config={'Source':st.column_config.LinkColumn('Source',display_text='Open posting'),'Annual midpoint':st.column_config.NumberColumn('Annual midpoint',format='%.0f')})
        else: st.info('No evidence matches this filter.')
        if rows:
            selected=st.selectbox('Inspect supporting excerpts',[row['Posting ID'] for row in rows]); item=next(e for e in b.evidence if e['id']==selected)
            st.json({k:item.get(k) for k in ('skill_quotes','work_quote','qualifications','responsibilities')})
    with audit:
        st.subheader('Search and decision audit')
        a,c,d=st.columns(3); a.metric('Retrieved',notes['postings_retrieved']); c.metric('Assessed',notes['postings_assessed']); d.metric('Broadening retries',notes['retries'])
        with st.expander('Search plan',expanded=True): st.json(notes['plan'])
        with st.expander('Questions and answers',expanded=True):
            if notes['questions_and_answers']: st.json(notes['questions_and_answers'])
            else: st.caption('No clarification required.')
        with st.expander('Search tool activity'): st.json(notes['searches'])
        st.subheader('Assumptions & limitations')
        for item in notes['assumptions']: st.text('• '+item)
    st.divider(); st.subheader('Export the brief')
    a,c,d=st.columns(3); prefix=''
    a.download_button('Download JSON',b.model_dump_json(indent=2),prefix+'brief.json','application/json',use_container_width=True)
    c.download_button('Download Markdown',markdown(b),prefix+'brief.md','text/markdown',use_container_width=True)
    d.download_button('Download PDF',pdf_bytes(b),prefix+'brief.pdf','application/pdf',use_container_width=True)
    with st.expander('Copy report text'): st.code(markdown(b),language=None)
    st.caption('Exports include provenance, confidence, run notes and evidence references.')
    st.markdown('Data source: [The Adzuna API](https://www.adzuna.co.uk/)')


def sync_preferences(prefs):
    state = st.session_state
    if state.memory_user == 'local-owner':
        st.caption('Saved on this computer for future searches.')
        return
    # Shared servers keep separate stores. Only validated defaults cross sessions.
    bridge = st.components.v2.component('scout_preferences', js="""
    export default function({data, setStateValue}) {
        const key = "talent-scout.preferences.v1";
        try {
            if (data.read) {
                let value = {};
                try { value = JSON.parse(localStorage.getItem(key) || "{}"); }
                catch (e) { if (!(e instanceof SyntaxError)) throw e; }
                setStateValue("snapshot", {value, ok:true});
            } else if (data.write) {
                if (Object.keys(data.value).length)
                    localStorage.setItem(key, JSON.stringify(data.value));
                else localStorage.removeItem(key);
            }
        } catch (e) { setStateValue("snapshot", {ok:false}); }
    }
    """)
    current = prefs.get()
    initial = 'browser_defaults' not in state
    changed = not initial and state.browser_defaults != current
    event = bridge(key='scout_defaults', data=dict(read=initial, write=changed, value=current),
                   on_snapshot_change=lambda: None)
    snapshot = event.snapshot
    if initial and snapshot is not None:
        if snapshot.get('ok'):
            saved = prefs.validated(snapshot.get('value'))
            if saved:
                prefs.store.put(prefs.namespace, 'format', saved)
        state.browser_defaults = prefs.get()
    elif changed:
        state.browser_defaults = current
    if snapshot is not None and not snapshot.get('ok'):
        st.warning('Browser storage unavailable. Preferences apply only to this session.')
    elif initial and snapshot is None:
        st.caption('Loading browser preferences…')
        if st.context.headers.get('User-Agent'):
            st.stop()
    else:
        st.caption('Saved in this browser until you clear preferences or site data.')

# Streamlit's native sidebar close/reopen controls remain visible (desktop and mobile).
with st.sidebar:
    st.markdown('<div class="brand">◈ Talent Scout Studio</div>',unsafe_allow_html=True)
    st.caption('Talent market intelligence')
    st.button('＋ New research',on_click=reset,use_container_width=True,type='primary')
    st.divider(); st.caption('SAVED PREFERENCES')
    sync_preferences(memory())
    saved_prefs=memory().get()
    PREF_LABELS={'currency':'Currency','arrangement':'Work mode','seniority':'Seniority'}
    if not saved_prefs:
        st.caption('No saved preferences yet. Try "Remember currency INR" or "Remember work mode remote".')
    else:
        st.dataframe([{'Preference':PREF_LABELS.get(k,k.title()),'Value':v} for k,v in saved_prefs.items()],hide_index=True,use_container_width=True)
        for k in list(saved_prefs):
            if st.button(f'Clear {PREF_LABELS.get(k,k)}',key=f'clear_pref_{k}',use_container_width=True):
                memory().apply(('delete',k)); st.rerun()
        if st.button('Clear all preferences',key='clear_all_prefs',use_container_width=True):
            memory().apply(('reset',None)); st.rerun()

    conversation_sidebar()

result=st.session_state.result; run=st.session_state.run; failed=st.session_state.busy_failed
pending=bool(result and result.get('__interrupt__')); pause=result['__interrupt__'][0].value if pending else None
approval=bool(pause and pause['kind']=='approval'); complete=bool(result and 'brief' in result); terminal=bool(result and not pending and not complete)
if not result and not failed:
    st.markdown('''<div class="studio-hero"><div class="eyebrow">TALENT MARKET INTELLIGENCE</div><h1>Hire with evidence, not assumptions.</h1></div>''',unsafe_allow_html=True)
else:
    st.markdown('<div class="chat-kicker">RESEARCH WORKSPACE</div>',unsafe_allow_html=True)
    workflow(6 if complete else 2 if approval else 1 if pending else 0)
left,right=st.columns([2.6,1],gap='large')
with left:
    st.subheader('Research conversation')
    if not result and not failed:
        st.caption('Start with a role and location. I will ask only what is needed.')
        a,c=st.columns(2)
        a.button('Data Analyst · Bangalore',on_click=set_request,args=('Data Analyst, Bangalore',),use_container_width=True)
        c.button('Engineer · Texas',on_click=set_request,args=('Engineer, Texas',),use_container_width=True)
    with st.container(height=440,border=True): render_history(st.session_state.history, pending=pending and not failed, approval=approval, pause=pause)
    if failed: st.error('The active run could not continue. Start new research to retry safely.')
    elif pending: st.info('Waiting for plan approval' if approval else 'Waiting for clarification')
    elif terminal: st.warning('Research stopped without a report. Start a new request with a specific role and location.')
    elif complete: st.success('Brief ready · Ask a follow-up or explore the report below.')
    placeholder='Or type Approve / Edit titles: …' if approval else 'Or reply to the agent here…' if pending else 'Ask a follow-up or refine this brief…' if complete else 'Describe your hiring requirements…'
    typed=st.chat_input(placeholder,key='research_chat',max_chars=2000,disabled=failed or terminal)
    inline_edit=st.session_state.pop('inline_edit',None)
    text=typed or st.session_state.pop('example_request',None)
    if (text or (inline_edit and pending and approval)) and not (failed or terminal):
        if inline_edit and pending and approval:
            titles_preview=', '.join(inline_edit.get('titles') or []) or 'unchanged'
            add_message('user',f"Edit plan — titles: {titles_preview}; days: {inline_edit['days']}; target: {inline_edit['target']}")
        else:
            text=text.strip(); add_message('user',text)
        new_run=None
        try:
            if inline_edit and pending and approval:
                with st.spinner('Updating your search plan…'):
                    output=run.resume(inline_edit)
                st.session_state.result=output; add_message('assistant',agent_reply(output))
            elif (command:=memory_command(text)) and not pending:
                add_message('assistant',memory().apply(command))
            elif text.casefold() in ('/cancel','cancel research') and pending:
                if run: run.close()
                st.session_state.run=None; st.session_state.result={ 'cancelled':True }; add_message('assistant','Research cancelled. Select New research to start again.')
            elif pending:
                answer=normalize_approval(text) if approval else text
                with st.spinner('Resuming your research thread…'):
                    output=run.resume(answer)
                st.session_state.result=output; add_message('assistant',agent_reply(output))
            elif complete:
                with st.spinner('Reviewing your follow-up…'):
                    intent=parse_followup(text,run.model if run else None,result['brief']['run_notes']['request'])
                    if intent.action=='unsupported' and not run:
                        from scout.providers import create_model
                        intent=parse_followup(text,create_model(),result['brief']['run_notes']['request'])
                    if intent.action=='filter':
                        revised=filter_report(result,intent); st.session_state.revisions=(st.session_state.revisions+[deepcopy(result['brief'])])[-10:]; st.session_state.result=revised; add_message('assistant',f"Updated the sample to {revised['brief']['run_notes']['postings_analysed']} relevant ads and recalculated all statistics. The previous report remains in version history.")
                    elif intent.action=='rewrite':
                        revised=rewrite_report(result,intent.tone); st.session_state.revisions=(st.session_state.revisions+[deepcopy(result['brief'])])[-10:]; st.session_state.result=revised; add_message('assistant','I updated the executive summary without changing the verified metrics or evidence.')
                    elif intent.action=='explain': add_message('assistant',explain_report(result,intent.explain))
                    elif intent.action=='research' and intent.research_request:
                        from scout.runtime import Run
                        prefs=memory(); new_run=Run(50,store=prefs.store,user_id=st.session_state.memory_user)
                        with st.spinner('Preparing your hiring research…'):
                            output=new_run.start(intent.research_request,True)
                        st.session_state.chat_id = uuid4().hex
                        if run: run.close()
                        st.session_state.run=new_run; st.session_state.result=output; st.session_state.revisions=[]; add_message('assistant',agent_reply(output))
                    else: add_message('assistant','I can filter by work arrangement, salary availability, skill or exact employer; explain an insight; or revise the executive-summary tone. Company size and candidate supply are not verified. For a new market, start New research or ask explicitly to research that market.')
            else:
                from scout.runtime import Run
                prefs=memory(); new_run=Run(50,store=prefs.store,user_id=st.session_state.memory_user)
                with st.spinner('Preparing your hiring research…'): output=new_run.start(text,True)
                st.session_state.run=new_run; st.session_state.result=output; add_message('assistant',agent_reply(output))
        except ConfigurationError as err:
            if new_run: new_run.close()
            add_message('assistant',str(err))
        except ValueError as err:
            if new_run: new_run.close()
            add_message('assistant','Please check the request or reply using the approval instructions.')
        except Exception as err:
            from scout.graph import LLMCallError
            if new_run: new_run.close()
            if isinstance(err,LLMCallError):
                add_message('assistant',str(err))
            else:
                if pending: st.session_state.busy_failed=True
                add_message('assistant','Unable to complete that action. Check local setup, model availability, API quota or network connectivity. No provider error details are displayed.')
        st.session_state.save_chat = True
        st.rerun()
with right:
    with st.container(border=True):
        st.markdown('<div class="chat-kicker">RESEARCH STATUS</div>',unsafe_allow_html=True)
        if complete: st.subheader('Brief ready'); st.caption('Review and refine your evidence.')
        elif pending: st.subheader('Waiting for you'); st.caption('Approve the plan' if approval else 'Clarify the hiring request')
        elif failed or terminal: st.subheader('Research stopped')
        else: st.subheader('Ready to research'); st.caption('Enter a hiring request to get started.')
        if approval:
            req = pause.get('request', {})
            for key, label in PREF_LABELS.items():
                if req.get(key) and req[key] != 'any':
                    st.text(f'{label}: {req[key]}')
            p=pause['plan']; st.text(p['location']+' · '+str(p['days'])+' days'); st.text('Target: '+str(p['target'])+' relevant ads'); st.caption('Reply Approve, Edit titles: …, Edit days: 60, or Edit target: 100.')
    with st.container(border=True):
        st.subheader('What you will receive'); st.markdown('**Market demand** · Job ads and hiring employers.\n\n**Compensation** · Advertised salary benchmarks.\n\n**Skills & work modes** · Evidence from postings.\n\n**Client-ready brief** · Recommendations and source links.')
    st.caption('Preferences: say “Remember currency INR”, “Remember work mode remote”, or manage them in the sidebar. Native salary currency is retained if conversion is unavailable.')
if complete and not failed:
    st.divider(); report(Brief.model_validate(result['brief']))
    if st.session_state.revisions:
        with st.expander('Previous report versions'):
            for i,old in enumerate(st.session_state.revisions,1):
                st.download_button(f'Download version {i} (JSON)',json.dumps(old,ensure_ascii=False,indent=2),f'brief_v{i}.json','application/json',key=f'revision_{i}')
