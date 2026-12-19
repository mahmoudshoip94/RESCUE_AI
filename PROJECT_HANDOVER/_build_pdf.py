from pathlib import Path
import html
import re

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether, HRFlowable

ROOT = Path(__file__).parent
SOURCE = ROOT / 'PROJECT_HANDOVER.md'
DEST = ROOT / 'PROJECT_HANDOVER.pdf'
pdfmetrics.registerFont(TTFont('Arial', 'C:/Windows/Fonts/arial.ttf'))
pdfmetrics.registerFont(TTFont('Arial-Bold', 'C:/Windows/Fonts/arialbd.ttf'))
pdfmetrics.registerFontFamily('Arial', normal='Arial', bold='Arial-Bold')

NAVY = colors.HexColor('#142237')
BLUE = colors.HexColor('#17669a')
PALE = colors.HexColor('#eaf1f6')
GREY = colors.HexColor('#455468')
styles = {
    'title': ParagraphStyle('title', fontName='Arial-Bold', fontSize=21, leading=25, textColor=NAVY, spaceAfter=13),
    'h1': ParagraphStyle('h1', fontName='Arial-Bold', fontSize=14, leading=18, textColor=BLUE, spaceBefore=17, spaceAfter=7, keepWithNext=True),
    'h2': ParagraphStyle('h2', fontName='Arial-Bold', fontSize=10.5, leading=14, textColor=NAVY, spaceBefore=12, spaceAfter=5, keepWithNext=True),
    'h3': ParagraphStyle('h3', fontName='Arial-Bold', fontSize=9, leading=12, textColor=NAVY, spaceBefore=9, spaceAfter=4, keepWithNext=True),
    'body': ParagraphStyle('body', fontName='Arial', fontSize=8.5, leading=12.5, textColor=NAVY, spaceAfter=7),
    'bullet': ParagraphStyle('bullet', fontName='Arial', fontSize=8.5, leading=12.5, leftIndent=14, firstLineIndent=-8, textColor=NAVY, spaceAfter=4),
    'quote': ParagraphStyle('quote', fontName='Arial', fontSize=8.5, leading=12.5, leftIndent=10, rightIndent=10, textColor=GREY, spaceAfter=7),
    'code': ParagraphStyle('code', fontName='Arial', fontSize=7.5, leading=11, leftIndent=8, textColor=NAVY, spaceAfter=0),
    'cell': ParagraphStyle('cell', fontName='Arial', fontSize=7, leading=9.5, textColor=NAVY),
    'cellhead': ParagraphStyle('cellhead', fontName='Arial-Bold', fontSize=7, leading=9.5, textColor=colors.white),
}

def inline(s):
    s = html.escape(s.strip())
    s = re.sub(r'\[([^]]+)\]\(([^)]+)\)', r'\1 (\2)', s)
    s = re.sub(r'`([^`]+)`', r'<font color="#17669a">\1</font>', s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'<b>\1</b>', s)
    return s.replace('  ', ' ')

lines = SOURCE.read_text(encoding='utf-8').splitlines()
story = []
i = 0
while i < len(lines):
    line = lines[i]
    if not line.strip():
        i += 1
        continue
    if line.startswith('```'):
        i += 1
        code = []
        while i < len(lines) and not lines[i].startswith('```'):
            code.append(lines[i])
            i += 1
        if code:
            cell = [Paragraph(html.escape(x).replace(' ', '&nbsp;'), styles['code']) for x in code]
            t = Table([[p] for p in cell], colWidths=[500], hAlign='LEFT')
            t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),PALE),('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),1),('BOTTOMPADDING',(0,0),(-1,-1),1)]))
            story.extend([t,Spacer(1,8)])
        i += 1
        continue
    if line.startswith('|'):
        block=[]
        while i<len(lines) and lines[i].startswith('|'):
            block.append(lines[i]); i+=1
        rows=[]
        for item in block:
            cells=[x.strip() for x in item.strip().strip('|').split('|')]
            if all(re.fullmatch(r':?-{3,}:?',x or '') for x in cells):
                continue
            rows.append(cells)
        if rows:
            n=max(map(len,rows)); widths=[500/n]*n
            if n==4: widths=[105,130,135,130]
            if n==5: widths=[62,62,125,125,126]
            data=[]
            for ri,row in enumerate(rows):
                data.append([Paragraph(inline(row[c] if c<len(row) else ''),styles['cellhead' if ri==0 else 'cell']) for c in range(n)])
            t=Table(data,colWidths=widths,repeatRows=1,hAlign='LEFT',splitByRow=1)
            t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,PALE]),('GRID',(0,0),(-1,-1),0.35,colors.HexColor('#c8d5df')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
            story.extend([t,Spacer(1,8)])
        continue
    if line.startswith('# '):
        story.append(Paragraph(inline(line[2:]),styles['title']))
        story.append(HRFlowable(width='100%',thickness=1.2,color=BLUE,spaceAfter=12))
    elif line.startswith('## '): story.append(Paragraph(inline(line[3:]),styles['h1']))
    elif line.startswith('### '): story.append(Paragraph(inline(line[4:]),styles['h2']))
    elif line.startswith('#### '): story.append(Paragraph(inline(line[5:]),styles['h3']))
    elif line.startswith('> '): story.append(Paragraph(inline(line[2:]),styles['quote']))
    elif re.match(r'^\d+\. ',line): story.append(Paragraph(inline(line),styles['bullet']))
    elif line.startswith('- '): story.append(Paragraph('&bull; '+inline(line[2:]),styles['bullet']))
    else:
        parts=[line.strip()]
        while i+1<len(lines) and lines[i+1].strip() and not re.match(r'^(#|\||```|>|- |\d+\. )',lines[i+1]):
            i+=1; parts.append(lines[i].strip())
        story.append(Paragraph(inline(' '.join(parts)),styles['body']))
    i+=1

def decorate(canvas,doc):
    w,h=A4
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor('#d7e2ea'))
    canvas.line(48,h-42,w-48,h-42)
    canvas.setFont('Arial-Bold',7)
    canvas.setFillColor(GREY)
    canvas.drawString(48,h-35,'RESCUE AI  |  TECHNICAL PROJECT HANDOVER')
    canvas.setFont('Arial',7)
    canvas.drawString(48,29,'Version 4  |  Audit: 18 Dec 2026')
    canvas.drawRightString(w-48,29,f'{doc.page}')
    canvas.restoreState()

doc=SimpleDocTemplate(str(DEST),pagesize=A4,rightMargin=48,leftMargin=48,topMargin=54,bottomMargin=48,title='RESCUE AI Technical Project Handover',author='Project handover audit')
doc.build(story,onFirstPage=decorate,onLaterPages=decorate)
print(DEST)
