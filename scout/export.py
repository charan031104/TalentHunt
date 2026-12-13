"""Client-readable PDF, generated from the same validated brief as JSON/Markdown."""
from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.pagesizes import A4
from .dashboard import safe_url

def pdf_bytes(b):
    buf=BytesIO(); styles=getSampleStyleSheet(); styles.add(ParagraphStyle(name='BodySmall',parent=styles['BodyText'],fontSize=9,leading=13,spaceAfter=5,splitLongWords=True)); styles['Heading1'].textColor=colors.HexColor('#087F79'); styles['Heading2'].textColor=colors.HexColor('#153B45')
    story=[]
    def text(s,style='BodySmall'): story.append(Paragraph(escape(str(s)),styles[style]))
    def heading(s): text(s,'Heading2')
    text('Talent Scout Studio','Heading1'); text('Talent market brief | '+b.run_notes['source']); text('As of '+b.run_notes['as_of']); heading('Executive summary')
    for s in b.summary: text(s)
    heading('Compensation benchmarks'); sal=b.recommendations.salary
    money=lambda x: 'Not available' if x is None else f'{sal.currency} {x:,.2f}'
    rows=[['25th percentile','Median','75th percentile'],[money(sal.p25),money(sal.median),money(sal.p75)]]
    table=Table(rows,colWidths=[155]*3); table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#153B45')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('BACKGROUND',(0,1),(-1,1),colors.HexColor('#E2F2EF')),('BOTTOMPADDING',(0,0),(-1,-1),9),('TOPPADDING',(0,0),(-1,-1),9)])); story.append(table); text(f'{sal.count} usable annual advertised salary midpoints.')
    heading('Evidence-backed insights')
    for i in b.insights:
        text(f'{i.dimension} | {i.confidence} confidence | n={i.postings}','Heading3'); text(i.finding); text('Evidence IDs: '+(', '.join(i.evidence_ids) or 'None'))
    heading('Recommendations'); text('Title: '+b.recommendations.title); text('Lead skills: '+(', '.join(b.recommendations.top_skills) or 'Insufficient evidence')); text('Annual salary band: '+money(sal.p25)+' – '+money(sal.p75)); heading('Hiring outlook'); text(b.hiring_outlook.label+' — '+b.hiring_outlook.reason)
    heading('Run notes'); text('Search plan: '+str(b.run_notes['plan'])); text(f"Analysed: {b.run_notes['postings_analysed']}; broadening retries: {b.run_notes['retries']}")
    for q in b.run_notes['questions_and_answers']: text(str(q))
    for a in b.run_notes['assumptions']: text(a)
    if b.run_notes.get('revision'): text('Revision: '+str(b.run_notes['revision']))
    heading('Source index')
    for e in b.evidence:
        text(f"{e['id']} | {e['title']} | {e['company']} | {e['location']}")
        if url:=safe_url(e.get('url')): text(url)
    def footer(c,doc):
        c.setFillColor(colors.HexColor('#607588')); c.setFont('Helvetica',8); c.drawString(44,28,'Talent Scout Studio | Evidence-based research'); c.drawRightString(A4[0]-44,28,str(doc.page))
    SimpleDocTemplate(buf,pagesize=A4,leftMargin=44,rightMargin=44,topMargin=38,bottomMargin=45,title='Talent market brief').build(story,onFirstPage=footer,onLaterPages=footer); return buf.getvalue()
