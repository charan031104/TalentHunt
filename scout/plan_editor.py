"""Validate one-run plan edits without changing saved preferences."""
from .models import COUNTRIES, Plan, Request


def revise(request, plan, edits):
    req = Request.model_validate(request).model_dump()
    p = Plan.model_validate(plan).model_dump()
    for key in p:
        if key in edits:
            p[key] = edits[key]
    if not isinstance(p['titles'], list) or not p['titles'] or any(
        not isinstance(t, str) or not t.strip() or len(t.strip()) > 120 for t in p['titles']
    ):
        raise ValueError("Enter at least one title, up to 120 characters each.")
    p['titles'] = list(dict.fromkeys(t.strip() for t in p['titles']))
    if len(p['titles']) > 5:
        raise ValueError("Use up to five job titles.")
    if p['country'] not in COUNTRIES:
        raise ValueError("Choose a supported country.")
    plan = Plan.model_validate(p)
    if not plan.location or len(plan.location) > 120:
        raise ValueError("Enter a location up to 120 characters.")
    for key in ('seniority', 'arrangement', 'must_have', 'currency'):
        if key in edits:
            req[key] = edits[key]
    if req['currency'] and req['currency'] not in COUNTRIES.values():
        raise ValueError("Choose a supported currency or native market currency.")
    req.update(role=plan.titles[0], location=plan.location, country=plan.country, days=plan.days)
    return Request.model_validate(req).model_dump(), plan


def editor(pause, key):
    import streamlit as st
    from .graph import COUNTRY_NAMES
    from .memory import CURRENCIES
    p = pause['plan']
    req = pause.get('request', {})
    modes = ['any', 'remote', 'hybrid', 'on-site']
    levels = list(dict.fromkeys(['', 'intern', 'junior', 'mid', 'senior', 'staff',
                                 'lead', 'principal', req.get('seniority', '')]))
    currencies = [''] + sorted(CURRENCIES)
    countries = sorted(COUNTRIES, key=COUNTRY_NAMES.get)
    skills = req.get('must_have', [])
    with st.form(key=key, border=False):
        titles = st.text_input('Job titles (first is primary)', ', '.join(p['titles']),
                               help='Enter up to five titles separated by commas.')
        a, b = st.columns(2)
        location = a.text_input('Location', p['location'], max_chars=120)
        country = b.selectbox('Country', countries, index=countries.index(p['country']),
                              format_func=lambda c: f"{COUNTRY_NAMES[c]} ({c.upper()})")
        a, b = st.columns(2)
        days = a.number_input('Date window (days)', 1, 90, int(p['days']), 1)
        target = b.number_input('Target ads', 1, 300, int(p['target']), 1)
        a, b = st.columns(2)
        level = a.selectbox('Seniority', levels, index=levels.index(req.get('seniority', '')),
                            format_func=lambda v: v.title() if v else 'Any')
        mode = b.selectbox('Work mode', modes, index=modes.index(req.get('arrangement', 'any')),
                           format_func=str.capitalize)
        required = st.multiselect('Must-have skills', options=skills, default=skills,
                                  accept_new_options=True, max_selections=12,
                                  placeholder='Type a skill and press Enter')
        currency = st.selectbox('Currency', currencies,
                                index=currencies.index(req.get('currency')) if req.get('currency') in currencies else 0,
                                format_func=lambda v: v or 'Native market currency')
        a, b = st.columns(2)
        apply = a.form_submit_button('Apply edits', use_container_width=True)
        approve = b.form_submit_button('Approve & run search', type='primary', use_container_width=True)
    if not (apply or approve):
        return
    edits = dict(titles=[t.strip() for t in titles.split(',') if t.strip()],
                 location=location.strip(), country=country, days=days, target=target,
                 seniority=level, arrangement=mode, must_have=required, currency=currency)
    if any(not s.strip() or len(s.strip()) > 70 for s in required):
        st.error('Each skill must contain 1 to 70 characters.')
        return
    try:
        _, updated = revise(req, p, edits)
    except ValueError as exc:
        st.error(str(exc))
        return
    changed = updated.model_dump() != p or any(
        edits[k] != req.get(k, default) for k, default in
        [('seniority',''), ('arrangement','any'), ('must_have',[]), ('currency','')])
    if changed:
        st.session_state.inline_edit = edits
    elif approve:
        st.session_state.example_request = 'Approve'
    else:
        st.info('No changes to apply.')
