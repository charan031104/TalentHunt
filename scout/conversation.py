"""Pure presentation helpers. Graph state, not the transcript, controls execution."""
import re

GREETING = ('Hello! I’m your talent market scout. Tell me the role and location you’re hiring for, '
            'plus any preferences such as seniority, work arrangement or currency. '
            'I’ll clarify only what is needed, then research the market.')


def initial_history():
    return [{'role': 'assistant', 'text': GREETING}]


def agent_reply(result):
    """Display only actual questions or a validated completion; no invented progress."""
    if result.get('__interrupt__'):
        pause = result['__interrupt__'][0].value
        questions = '\n'.join(f'{i}. {q}' for i, q in enumerate(pause['questions'], 1))
        if pause['kind'] == 'approval':
            p = pause['plan']
            return ('Here is my proposed research plan.\n\n'
                    f"Titles: {', '.join(p['titles'])}\nLocation: {p['location']} ({p['country'].upper()})\n"
                    f"Date range: {p['days']} days (may broaden to 90 days if sparse)\nTarget: {p['target']} relevant postings\n"
                    f"Seniority: {pause.get('request',{}).get('seniority') or 'Any'}\nWork mode: {pause.get('request',{}).get('arrangement','any')}\nMust-have skills: {', '.join(pause.get('request',{}).get('must_have',[])) or 'None specified'}\nCurrency: {pause.get('request',{}).get('currency') or 'Native market currency'}\n\n"
                    'Reply “Approve” to proceed, or “Edit titles: title 1, title 2” to modify the title variants. You can also reply “Edit days: 60” or “Edit target: 100”. After an edit I will ask you to approve again. '
                    'To change the role or location, start a new research thread.')
        return 'Before I search, could you clarify the following?\n\n' + questions + '\n\nYou can answer in a single message.'
    if 'brief' in result:
        notes = result['brief']['run_notes']
        n = notes['postings_analysed']
        return (f'Research complete. I analysed {n} relevant sampled job ads. '
                'The market brief below includes the evidence, confidence levels, recommendations and limitations. '
                'You can ask me to filter the sample, explain an insight, revise the tone or research a different market.')
    return 'The research ended without a completed brief. Please start a new research thread.'


def normalize_approval(text):
    """Translate explicit chat approval into the graph's narrow approval protocol.

    Never interpret an arbitrary conversational reply as search titles.
    """
    text = text.strip()
    normalized = ' '.join(re.sub(r'[.!?,]+', ' ', text.casefold()).split())
    if normalized in {'approve', 'approved', 'yes', 'yes proceed', 'proceed', 'go ahead', 'yes go ahead', 'looks good', 'okay proceed', 'ok proceed', 'approve plan', 'yes please proceed'}:
        return 'Approve'
    numeric = re.fullmatch(r'edit (days|target)\s*:\s*(\d{1,3})',text,re.I)
    if numeric:
        field, value=numeric[1].lower(),int(numeric[2])
        if 1<=value<=(90 if field=='days' else 300): return f'{field}:{value}'
        raise ValueError('Days must be 1–90; target must be 1–300.')
    match = re.fullmatch(r'edit titles\s*:\s*(.+)', text, flags=re.I | re.S)
    if match:
        titles = [t.strip() for t in match.group(1).split(',') if t.strip()]
        if 1 <= len(titles) <= 4 and all(len(t) <= 120 and '\n' not in t for t in titles):
            return ', '.join(titles)
    raise ValueError('Reply “Approve” or “Edit titles: title 1, title 2” (up to four variants). To change the role or location, start a new research thread.')
