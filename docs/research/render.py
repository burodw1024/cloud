from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph,Table,TableStyle
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.colors import HexColor as C
from pathlib import Path
import re
c=Canvas('BURO-study.pdf',pagesize=(595,842))
c.setTitle('Wording and access in multilingual microfinance reporting')
ink='#142E40'
green='#006C65'
def para(s,size=11.5,font='Times-Roman',color=ink):
    s=re.sub(r'\*\*(.*?)\*\*',r'<b>\1</b>',s)
    return Paragraph(s,ParagraphStyle('body',fontName=font,fontSize=size,leading=size*1.31,textColor=C(color)))
pages=Path('paper.md').read_text().split('\n---\n')
for i,page in enumerate(pages,1):
    c.setFillColor(C(green));c.setFont('Helvetica-Bold',9)
    c.drawString(50,803,'BURO BANGLADESH    /    RESEARCH')
    c.drawRightString(545,803,'INTERNAL MANUSCRIPT     2.0')
    c.setStrokeColor(C('#B5CDCE'));c.line(50,791,545,791);c.line(50,51,545,51)
    c.setFont('Helvetica',9);c.drawString(50,34,'Enterprise analytics     /     Software case study');c.drawRightString(545,34,f'{i:02}    /    {len(pages):02}')
    lines=page.splitlines()
    for scale in [1,.97,.94,.91,.88,.85]:
        y=775;items=[];j=0
        while j<len(lines):
            l=lines[j];j+=1;gap=9
            if l.startswith('|'):
                rows=[]
                while True:
                    rows.append([para(v,9.5*scale,'Helvetica' if rows else 'Helvetica-Bold',ink if rows else '#FFFFFF') for v in l.strip('|').split('|')])
                    if j==len(lines) or not lines[j].startswith('|'):break
                    l=lines[j];j+=1
                p=Table(rows,colWidths={2:[142,353],3:[102,185,208],4:[157,98,104,136]}[len(rows[0])],style=TableStyle([('BACKGROUND',(0,0),(-1,0),C(green)),('ROWBACKGROUNDS',(0,1),(-1,-1),[C('#EAF3F2'),C('#F5F8FA')]),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]))
            elif l.startswith('# '):p=para(l[2:],29*scale,'Helvetica-Bold')
            elif l.startswith('## '):p=para(l[3:],(17 if i==1 else 22)*scale,'Helvetica-Bold',green if i==1 else ink)
            elif l.startswith('### '):y-=5;p=para(l[4:],13*scale,'Helvetica-Bold',green)
            elif l.startswith('`'):p=para(l.strip('`'),9*scale,'Courier');gap=3
            elif l.startswith('[') or l.startswith('**Table'):p=para(l,9.7*scale,'Helvetica');gap=6
            else:p=para(l,11.8*scale)
            y-=p.wrap(495,800)[1];items.append((p,y));y-=gap
        if y>=55:break
    print(i,scale,y)
    assert y>=50
    for p,y in items:p.drawOn(c,50,y)
    c.showPage()
c.save()
