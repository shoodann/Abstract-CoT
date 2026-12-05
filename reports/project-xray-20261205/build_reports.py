"""Build mirrored, source-linked Turkish PDF reports from audited experiment evidence.

Run audit_evidence.py first. This renderer only reads saved experiment records and
creates Markdown, figures, PDFs and a validation inventory; it never loads a model.
"""
import argparse, csv, html, json, math, os, re, shutil, statistics
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, CondPageBreak, Table, TableStyle, Image, KeepTogether
from report_content import TITLES, TECH, INTUITIVE

NAVY='#152E46';TEAL='#007F82';GOLD='#C58A2E';RED='#C65353';GRAY='#566575'
LABEL={'original_direct':'Baz direct','original_text':'Baz text','trained_direct':'Eğitilmiş direct','trained_text':'Eğitilmiş text','trained_abstract':'Abstract','repeated':'Tek kod','shuffled':'Karıştırılmış','random':'Rastgele','other_question':'Başka soru'}
def esc(t): return html.escape(str(t))
def fmt(v,n=2):return '—' if v is None else f'{v:.{n}f}'.replace('.',',')
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def jl(p):return [json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x.strip()]

class ReportDoc(SimpleDocTemplate):
    def afterFlowable(self,f):
        if hasattr(f,'section_id'):
            key=f.section_id;self.section_pages[key]=self.page
            self.canv.bookmarkPage(key);self.canv.addOutlineEntry(f.getPlainText(),key,0,False)

def make_figures(a,root,out):
    figs=out/'figures';figs.mkdir(exist_ok=True)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'axes.labelcolor':GRAY,'text.color':NAVY,'axes.titleweight':'bold','figure.facecolor':'white','savefig.facecolor':'white'})
    metrics=a['metrics']
    get=lambda v,c: next(r for r in metrics if r['version']==v and r['condition']==c)
    def save(fig,name):
        fig.savefig(figs/f'{name}.png',dpi=190,bbox_inches='tight');plt.close(fig)
    fig,axs=plt.subplots(1,2,figsize=(10,3.7),sharey=True)
    for ax,vs in zip(axs,[['pilot-002','v2','v3'],['v4','v5','v6','v7']]):
        x=np.arange(len(vs));w=.24
        for k,c in enumerate(['original_text','trained_direct','trained_abstract']):
            vals=[get(v,c)['accuracy_pct'] for v in vs]
            bars=ax.bar(x+(k-1)*w,vals,w,color=[GRAY,GOLD,TEAL][k],label=LABEL[c])
            ax.bar_label(bars,padding=3,fontsize=8,fmt='%g')
        ax.set_xticks(x,vs);ax.set_ylim(0,94);ax.set_title('N=25 • aynı sorular' if len(vs)==3 else 'N=100 • aynı sorular');ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
    axs[0].set_ylabel('Doğruluk (%)');fig.legend(*axs[0].get_legend_handles_labels(),loc='lower center',ncol=3,frameon=False,bbox_to_anchor=(.5,-.05));fig.tight_layout();save(fig,'timeline')
    fig,ax=plt.subplots(figsize=(9.4,3.6));cs=['original_direct','original_text','trained_direct','trained_text','trained_abstract'];rows=[get('v7',c) for c in cs];xs=np.arange(5)
    bars=ax.bar(xs,[r['accuracy_pct'] for r in rows],color=[GRAY,NAVY,GOLD,'#648BB5',TEAL],width=.6)
    errs=np.array([[r['accuracy_pct']-r['wilson95_low_pct'] for r in rows],[r['wilson95_high_pct']-r['accuracy_pct'] for r in rows]])
    ax.errorbar(xs,[r['accuracy_pct'] for r in rows],yerr=errs,fmt='none',ecolor=NAVY,capsize=4,linewidth=1)
    ax.bar_label(bars,padding=3,fontsize=11,fmt='%g');ax.set_xticks(xs,[LABEL[c].replace(' ','\n',1) for c in cs]);ax.set_ylabel('Doğruluk (%)');ax.set_ylim(0,100);ax.set_title('V7 • vLLM • aynı 100 soru');ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True);fig.tight_layout();save(fig,'v7_accuracy')
    fig,ax=plt.subplots(figsize=(9.5,3.4));cs=['trained_abstract','shuffled','random','other_question','repeated'];x=np.arange(5);w=.34
    for off,masked,col,label in [(-w/2,False,TEAL,'vLLM: açık causal bağlam'),(w/2,True,GOLD,'HF: sayı maskeli cevap')]:
        vals=[get('v7',('masked_'+c if masked else c))['accuracy_pct'] for c in cs]
        bars=ax.bar(x+off,vals,w,color=col,label=label);ax.bar_label(bars,padding=3,fmt='%g')
    ax.set_xticks(x,[LABEL[c].replace(' ','\n') for c in cs]);ax.set_ylim(0,21);ax.set_ylabel('Doğruluk (%)');ax.legend(loc='upper left',frameon=False,fontsize=9);ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True);fig.tight_layout();save(fig,'interventions')
    fig,axs=plt.subplots(1,2,figsize=(10,3.5));vs=['pilot-002','v2','v3','v4','v5','v6','v7'];rows=[get(v,'trained_abstract') for v in vs]
    axs[0].bar(vs,[r['abstract_mean'] for r in rows],color=TEAL);axs[0].axhline(128,color=RED,linestyle='--',linewidth=1);axs[0].set_ylabel('Ortalama kod sayısı');axs[0].set_title('Uzunluk = başarı değildir')
    axs[1].bar(vs,[r['active_codes'] for r in rows],color=GOLD);axs[1].set_ylim(0,70);axs[1].set_ylabel('Etkin içerik kodu / 64');axs[1].set_title('Çeşitlilik = anlam değildir')
    for ax in axs:ax.tick_params(axis='x',labelsize=8);ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
    fig.tight_layout();save(fig,'code_usage')
    rows=jl(root/'experiments/abstract-cot-qwen3-4b-v7/grpo.jsonl');steps=[r['step'] for r in rows]
    fig,axs=plt.subplots(2,1,figsize=(9.5,4.9),sharex=True);axs[0].plot(steps,[r['kl'] for r in rows],color=RED,lw=1.2);axs[0].set_yscale('symlog',linthresh=.1);axs[0].set_ylabel('Kayıtlı KL (symlog)');axs[0].set_title('V7 • 200 GRPO grubu • max KL = 59,318')
    axs[1].bar(steps,[r['correct_count'] for r in rows],color=TEAL,width=1);axs[1].set_ylim(0,6.3);axs[1].set_ylabel('Doğru aday / 6');axs[1].set_xlabel('GRPO adımı');axs[1].text(.02,.8,'Toplam: 26 / 1.200 aday',transform=axs[1].transAxes)
    for ax in axs:ax.grid(alpha=.15);ax.set_axisbelow(True)
    fig.tight_layout();save(fig,'grpo')
    fig,ax=plt.subplots(figsize=(9.4,3.8))
    offsets={'original_direct':(6,-15),'original_text':(6,5),'trained_direct':(6,-15),'trained_text':(6,6),'trained_abstract':(6,8)}
    for c in ['original_direct','original_text','trained_direct','trained_text','trained_abstract']:
        r=get('v7',c);ax.scatter(r['seconds_mean'],r['accuracy_pct'],s=80,color=TEAL if c=='trained_abstract' else NAVY);ax.annotate(LABEL[c],(r['seconds_mean'],r['accuracy_pct']),xytext=offsets[c],textcoords='offset points',fontsize=9)
    ax.set_xlim(0,9.7);ax.set_ylim(0,100);ax.set_xlabel('Ortalama soru üretim süresi (s)');ax.set_ylabel('Doğruluk (%)');ax.set_title('V7 • kalite ve gecikme birlikte');ax.grid(alpha=.15);fig.tight_layout();save(fig,'quality_cost')
    return figs

def tables(a):
    m=a['metrics'];get=lambda v,c:next(r for r in m if r['version']==v and r['condition']==c)
    t={}
    t['splits']=(['Sürüm','Train / Val / Test','Faz / Rank','RL grubu'],[
      ['pilot-002','1.000 / 50 / 25','4 / 16','Yok'],['v2–v3','1.000 / 50 / 25','6 / 16','180'],['v4','3.800 / 100 / 100','6 / 32','300'],['v5–v6','2.600 / 100 / 100','4 / 32','200'],['v6.5','Yeni eğitim yok','v6 ağırlıkları','Yok'],['v7','2.600 / 100 / 100','4 / 32','200']])
    t['conditions']=(['Kısaltma','Model / ara yol','Ne ölçüyor?'],[
      ['OD / original_direct','Baz model; özel kod yok','Doğrudan cevap talimatı'],['OT / original_text','Baz model; metinsel çözüm','Öğrenme öncesi çözüm referansı'],['TD / trained_direct','Eğitilmiş model; özel kod yok','Normal davranışın korunması'],['TT / trained_text','Eğitilmiş model; metinsel çözüm','Metinsel muhakeme kontrolü'],['TA / trained_abstract','Eğitilmiş model; özel kod → cevap','Hedeflenen abstract yol']])
    for v,key in [('pilot-002','pilot'),('v2','v2'),('v3','v3'),('v4','v4'),('v5','v5'),('v6','v6'),('v7','v7')]:
        rs=[r for r in m if r['version']==v and r['kind']=='main']
        t[key]=(['Koşul','Doğru / N','Token / soru','Kod / soru','Süre (s)'],[[LABEL[r['condition']],f"{r['correct']}/{r['n']} (%{fmt(r['accuracy_pct'],0)})",fmt(r['tokens_mean']),fmt(r['abstract_mean']),fmt(r['seconds_mean'],3)] for r in rs])
    rs=[r for r in m if r['version']=='v6.5']
    t['v65']=(['Teşhis koşulu','Doğru / 100','Token / soru','Süre (s)'],[[r['condition'],str(r['correct']),fmt(r['tokens_mean']),fmt(r['seconds_mean'],3)] for r in rs])
    cs=['trained_abstract','shuffled','random','other_question','repeated']
    t['v7interventions']=(['Kod koşulu','vLLM doğru /100','Maskeli HF doğru /100'],[[LABEL[c],str(get('v7',c)['correct']),str(get('v7','masked_'+c)['correct'])] for c in cs])
    t['v7ablation']=(['Ön SFT kolu','TA / 50','Trained text / 25'],[['Kontrol / insan-CoT koruması','8','11'],['Bütün promptu kapat','1','9'],['Sayı maskesi','6','14'],['Bozuk kod unlikelihood','5','10'],['Sayı maskesi + unlikelihood','4','12']])
    t['buildhistory']=(['Commit','Hazırlık adımı'],[['a1fd5e2','Bağımsız LoRA pilotu ve dondurulmuş deney kayıtları'],['d515e0c','Smoke batch profili ve sade promptlar'],['c8bec01','Checkpoint inference ve birleşik HF export'],['92884b1','Varsayılan vLLM; diagnostics üretim sayacından ayrı'],['6da9444','Eşlenmiş müdahaleler ve görünmeyen stop tokenı kontrolü'],['5dbebdf','Tek donör yerine soru sırasına göre döngüsel donör'],['8fd65b6 / a433e72','Gerçek checkpoint kaydı, dört faz ve resume yolu']])
    t['v7timing']=(['Koşul','İlk normal token (s)','Cevap tavanı /100','Kod tavanı /100'],[[LABEL[r['condition']],fmt(r['ttft_mean'],3),str(r['answer_length_caps']),str(r['code_forced_closure'])] for r in m if r['version']=='v7' and r['kind']=='main'])
    t['codepaths']=(['Konum (abstract_cot_pilot/)','İşlem / denetlenecek sözleşme'],[['protocol.py:77–95','Dizi segmentleri, hedef maskesi ve izinli attention kenarları'],['modeling.py:56–98','Donmuş temel model, LoRA, yeni satırlar ve adapter kaydı'],['modeling.py:100–181','Prompt, SFT batch, text prefix ve Self-KL hedefi'],['modeling.py:183–235','4D attention bias ve sayı konumlarının seçimi'],['modeling.py:297–411','CF marjı, logit ayrımı, unlikelihood, teacher distillation'],['modeling.py:425–505','Cevap/kod CE dengesi ve marjinal entropi kaybı'],['modeling.py:549–736','Tekli/gruplu decode ve maskeli cevap cache yolu'],['runner.py:374–554','Trace üretimi, fazlar, optimizer, checkpoint ve devam'],['grpo.py:31–83 / 116–281','Rollout log-olasılığı, örnekleme, ödül ve gradyan'],['vllm_backend.py:54–185','Greedy izinli-token üretimi, süre, kod replay ve kayıt'],['judge.py:43–65','Hakem girdisi ve karakter kesme sözleşmesi']])
    t['sources']=(['Kaynak','Ne için kullanıldı?'],[
      ['experiments/abstract-cot-qwen3-4b-{sürüm}/manifest.json','Sabit veri/model revision, ayarlar, örnekleme'],
      ['data/{train,validation,test}.json','Soru kimliği, gold, bölümler arası çakışma'],
      ['training.jsonl / traces/ / trace-timing.jsonl','Fazlar, kayıplar, kod üretimi, süre'],
      ['grpo.jsonl / gpu.jsonl / events.jsonl','Ödül, KL, hakem, donanım ve oturum maliyeti'],
      ['vllm/{full,interventions}/answers.jsonl + manual-review.csv','Ham yanıt, kayıtlı etiket, token ve gecikme'],
      ['v7/masked_eval/*.jsonl','Özel HF protokolü; otomatik puan kaynağı'],
      ['abstract_cot_pilot/{modeling,grpo,protocol,runner,vllm_backend,judge}.py','Matematik–kod eşliği ve çalışma yolları'],
      ['reports/project-xray-20261205/audit.json + data/','Yeniden hesaplanan metrik ve kanıt envanteri']])
    r=[]
    for v in ['pilot-002','v2','v3','v4','v5','v6','v7']:
        info=a['versions'][v];events=[e for e in info['stage_events'] if e.get('stage')=='train' and e.get('event')=='end' and e.get('status')=='complete'];seconds=events[-1]['seconds'] if events else None
        g=info['gpu_train'];r.append([v,fmt(seconds/60 if seconds else None,1),fmt(g['util_mean_pct'],1),fmt(g['max_memory_mib'],0)])
    t['resources']=(['Sürüm','Train oturumu (dk)','Ort. GPU (%)','Tepe VRAM (MiB)'],r)
    return t

def register_fonts():
    fd=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
    for name,f,fallback in [('Body','arial.ttf','DejaVuSans.ttf'),('Body-Bold','arialbd.ttf','DejaVuSans-Bold.ttf'),('Body-Italic','ariali.ttf','DejaVuSans-Oblique.ttf'),('Mono','consola.ttf','DejaVuSansMono.ttf')]:
        font=fd/f
        if not font.exists():font=Path(matplotlib.get_data_path())/'fonts/ttf'/fallback
        pdfmetrics.registerFont(TTFont(name,str(font)))
    pdfmetrics.registerFontFamily('Body',normal='Body',bold='Body-Bold',italic='Body-Italic',boldItalic='Body-Bold')

def pdf_styles():
    return {
    'body':ParagraphStyle('body',fontName='Body',fontSize=10.1,leading=14.5,textColor=colors.HexColor(NAVY),spaceAfter=8),
    'h':ParagraphStyle('h',fontName='Body-Bold',fontSize=12.4,leading=17,textColor=colors.HexColor(TEAL),spaceBefore=10,spaceAfter=7,keepWithNext=True),
    'section':ParagraphStyle('section',fontName='Body-Bold',fontSize=21,leading=26,textColor=colors.HexColor(NAVY),spaceAfter=16,keepWithNext=True),
    'small':ParagraphStyle('small',fontName='Body',fontSize=8.1,leading=11.6,textColor=colors.HexColor(GRAY),spaceAfter=8),
    'cell':ParagraphStyle('cell',fontName='Body',fontSize=8.2,leading=11.4,textColor=colors.HexColor(NAVY)),
    'headercell':ParagraphStyle('headercell',fontName='Body-Bold',fontSize=8.2,leading=11.4,textColor=colors.white),
    'quote':ParagraphStyle('quote',fontName='Body',fontSize=9.2,leading=14,textColor=colors.HexColor(GRAY),leftIndent=10,rightIndent=10,spaceAfter=10),
    'equation':ParagraphStyle('equation',fontName='Body',fontSize=10.1,leading=16,textColor=colors.HexColor(TEAL),leftIndent=9,rightIndent=8,spaceBefore=3,spaceAfter=12),
    'coverTitle':ParagraphStyle('coverTitle',fontName='Body-Bold',fontSize=34,leading=40,textColor=colors.HexColor(NAVY),spaceAfter=17),
    'coverSub':ParagraphStyle('coverSub',fontName='Body',fontSize=15,leading=22,textColor=colors.HexColor(TEAL),spaceAfter=15)}

def render_table(header,rows,s,width):
    columns=len(header)
    if columns==5:weights=[.30,.19,.17,.16,.18]
    elif columns==4:weights=[.35,.25,.20,.20]
    elif columns==3:weights=[.28,.33,.39]
    else:weights=[.48,.52]
    text=lambda x,sty:Paragraph(esc(x).replace('\n','<br/>'),sty)
    cells=[[text(x,s['headercell']) for x in header]]+[[text(x,s['cell']) for x in row] for row in rows]
    table=Table(cells,colWidths=[width*w for w in weights],repeatRows=1,hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor(NAVY)),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.HexColor('#F0F5F7'),colors.white]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6),('LINEBELOW',(0,0),(-1,0),.5,colors.HexColor(TEAL)),('LINEBELOW',(0,1),(-1,-1),.25,colors.HexColor('#DCE4E8'))]))
    return table

def write_md(title,sections,t,examples,out,a):
    z=[f'# {title}','',f'5 Aralık 2026 · Pilot-002 → v7 · Kaynak commit: {a["git_head"]}','', 'Bu belge, aynı adlı PDF’nin metinsel kaynağıdır. Bölüm numaraları teknik ve sezgisel raporda eşleşir.','']
    for i,(heading,blocks) in enumerate(zip(TITLES,sections),1):
        z += [f'## {i}. {heading}','']
        for b in blocks:
            typ,val=b[:2]
            if typ=='h':z += ['### '+val,'']
            elif typ=='table':
                hd,rr=t[val];z+=['| '+' | '.join(hd)+' |','| '+' | '.join(['---']*len(hd))+' |'];z+=['| '+' | '.join(map(str,row))+' |' for row in rr];z+=['']
            elif typ=='figure':z += [f'![{b[2]}](figures/{val}.png)',b[2],'']
            elif typ=='example':z+=example_markdown(examples[val])+['']
            else:z += [('> ' if typ in ['box','quote','eq'] else '- ' if typ=='bul' else '')+val,'']
        extra={6:[('timeline','Sürümler arası doğruluk; N=25 ve N=100 ayrı paneller.')],10:[('code_usage','Kod uzunluğu ve çeşitlilik, doğruluğun yerine geçmez.')],13:[('interventions','V7 müdahaleleri; vLLM ve maskeli HF ayrı protokoller.'),('quality_cost','V7 kalite ve gecikme birlikte.')]}
        for name,cap in extra.get(i,[]):z += [f'![{cap}](figures/{name}.png)',cap,'']
        if i==16:
            hd,rr=t['resources'];z+=['### Hesaplama oturumlarının özeti','| '+' | '.join(hd)+' |','| '+' | '.join(['---']*len(hd))+' |'];z+=['| '+' | '.join(row)+' |' for row in rr];z+=['Train oturumu trace üretimini, SFT’yi, varsa RL ve hakem beklemesini içerir; saf GPU kernel süresi değildir.','']
    out.write_text('\n'.join(z),encoding='utf-8')

def pretty(x):
    repl={r'\frac{\sqrt{3}}{2}':'√3/2',r'\sqrt{3}':'√3',r'\circ':'°',r'\cos':'cos',r'\boxed{':'{',r'\text{':'{'}
    for k,v in repl.items():x=x.replace(k,v)
    return x.replace('$','').replace('\\','').replace('{','').replace('}','').replace('^°','°').strip()
def example_markdown(e):
    l,r=e['left'],e['right'];return [f'### Gerçek örnek · {l["id"]}',f'Soru: {l["problem"]}',f'Gold: {l["gold"]}',f'Sol: {l["condition"]}, doğru={l["saved_label"]}, {l["abstract_code_tokens"]} kod, {l["seconds"]:.3f} s',l['answer'],f'Sağ: {r["condition"]}, doğru={r["saved_label"]}, {r["abstract_code_tokens"]} kod, {r["seconds"]:.3f} s',r['answer']]

def render_pdf(path,title,subtitle,sections,a,t,examples,figs,technical):
    s=pdf_styles();width=A4[0]-38*mm;lastpages={}
    def decor(canvas,doc):
        canvas.saveState()
        if doc.page>1:
            canvas.setFillColor(colors.HexColor(TEAL));canvas.rect(19*mm,A4[1]-15*mm,15*mm,1.2*mm,fill=1,stroke=0)
            canvas.setFillColor(colors.HexColor(GRAY));canvas.setFont('Body',8);canvas.drawString(37*mm,A4[1]-15*mm,'ABSTRACT-CoT / PROJE RÖNTGENİ / '+('TEKNİK' if technical else 'SEZGİSEL'))
        canvas.setStrokeColor(colors.HexColor('#DCE4E8'));canvas.line(19*mm,15*mm,A4[0]-19*mm,15*mm)
        canvas.setFont('Body',8);canvas.setFillColor(colors.HexColor(GRAY));canvas.drawString(19*mm,10.6*mm,'5 ARALIK 2026  •  EREN / ARAŞTIRMA KAYDI');canvas.drawRightString(A4[0]-19*mm,10.6*mm,str(doc.page));canvas.restoreState()
    for passno in range(2):
        doc=ReportDoc(str(path),pagesize=A4,rightMargin=19*mm,leftMargin=19*mm,topMargin=22*mm,bottomMargin=21*mm,title=title,author='Eren — Abstract-CoT araştırma kaydı',subject='Pilot-002’den v7’ye yeniden hesaplanan deney incelemesi');doc.section_pages={}
        story=[Spacer(1,15*mm),Paragraph('ARAŞTIRMA DOSYASI / 01' if technical else 'ARAŞTIRMA DOSYASI / 02',s['h']),Spacer(1,9*mm),Paragraph('Bir özel alfabenin<br/>öğrenme yolculuğu',s['coverTitle']),Paragraph(subtitle,s['coverSub']),Paragraph('Qwen3-4B · LoRA · MATH Level 4–5<br/>İlk pilot → v2 → v3 → v4 → v5 → v6 → v6.5 → v7',s['body']),Spacer(1,8*mm)]
        brief='Normal metinsel çözüm becerisi belirgin biçimde toparlandı. Yararlı ve daha verimli bir abstract muhakeme kanalı ise henüz gösterilmedi.'
        story += [Paragraph(brief,s['coverSub']),Spacer(1,5*mm),render_table(['Son sürümden üç işaret','Kayıtlı sonuç'],[['Baz text → eğitilmiş text','79/100 → 71/100'],['Özgün abstract → tek kod kontrolü (vLLM)','7/100 → 14/100'],['Kod tavanına ulaşma (vLLM)','91/100']],s,width),Spacer(1,9*mm),Paragraph('İki ayrıntılı rapor, ortak 16 bölüm. Bu belge '+('matematik, kod yolları ve bilimsel geçerlilik ayrıntılarını açar.' if technical else 'aynı gelişimi sezgiler, gerçek örnekler ve neden-sonuç akışıyla anlatır.'),s['body']),Paragraph('Kanıt kesiti: '+a['git_head'][:12]+' · 5 Aralık 2026<br/>Doğrulukların kaynağı bölüm 1 ve 15’te açıklanır. Maskeli HF ve vLLM farklı protokollerdir.',s['small']),PageBreak()]
        story += [Paragraph('İki rapor için ortak yol haritası',s['section']),Paragraph('Önce anlamak için sezgisel, ayrıntıyı sınamak için teknik belgeyi kullan. Her iki PDF’de 4. bölüm aynı konuyu ele alır; yalnız anlatım derinliği değişir.',s['body'])]
        navrows=[[f'{i:02d}',heading,str(lastpages.get(f'section-{i}','—'))] for i,heading in enumerate(TITLES,1)]
        story += [render_table(['Bölüm','Konu','Bu PDF / sayfa'],navrows,s,width),Spacer(1,9),Paragraph('Okuma önerisi: Önce 2–5 ile sistemi kur; 6–13 ile gelişimi izle; 14’te gerçek cevapları gör; 15–16 ile bulgu ve sonraki adımı değerlendir.',s['body']),Paragraph('Kısaltmalar: OD baz direct, OT baz text, TD eğitilmiş direct, TT eğitilmiş text, TA eğitilmiş abstract. Native Qwen thinking bütün bu promptlarda kapalıdır; text koşulları normal cevap içinde çözüm ister.',s['small']),PageBreak()]
        for i,(heading,blocks) in enumerate(zip(TITLES,sections),1):
            if i>1:
                story += [PageBreak()] if i in [13,14,15,16] else [Spacer(1,14),CondPageBreak(190)]
            h=Paragraph(f'{i:02d}<br/>{esc(heading)}',s['section']);h.section_id=f'section-{i}';story.append(h)
            for block in blocks:
                typ,val=block[:2]
                if typ in ['p','h','quote','eq']:story.append(Paragraph(esc(val).replace('\n','<br/>'),s[{'p':'body','h':'h','quote':'quote','eq':'equation'}[typ]]))
                elif typ=='bul':story.append(Paragraph('• '+esc(val),s['body']))
                elif typ=='box':
                    box=Table([[Paragraph(esc(val),s['body'])]],colWidths=[width]);box.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#EAF4F3')),('BOX',(0,0),(-1,-1),.7,colors.HexColor('#B9D7D4')),('LEFTPADDING',(0,0),(-1,-1),11),('RIGHTPADDING',(0,0),(-1,-1),11),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),3)]));story += [Spacer(1,4),box,Spacer(1,12)]
                elif typ=='table':
                    hd,rr=t[val];story += [render_table(hd,rr,s,width),Spacer(1,8)]
                    if val=='v7ablation':story.append(Paragraph('Kaynak: v7/ablation/v7_ablation_report.md. Ham scratch sonuçları bu repoda yok; bu tablo tarihsel rapor düzeyindeki ön-çalışma kanıtıdır.',s['small']))
                    elif val=='buildhistory':story.append(Paragraph('Kaynak: Git commit geçmişi. Bunlar yeni doğruluk sonucu değil, yürütme ve ölçüm altyapısı değişiklikleridir.',s['small']))
                    elif val not in ['sources','conditions','splits','codepaths']:story.append(Paragraph('Kaynak: kayıtlı yanıtlar + önceki inceleme etiketleri; maskeli HF için auto_ok. Süre: soru üretimi; yükleme ve sonradan diagnostics ayrı. Ayrıntı: audit.json / data/metrics.csv.',s['small']))
                elif typ=='figure':
                    image=Image(str(figs/f'{val}.png'));ratio=image.imageHeight/image.imageWidth;image.drawWidth=width;image.drawHeight=width*ratio;image.hAlign='CENTER'
                    story.append(KeepTogether([image,Spacer(1,5),Paragraph(esc(block[2]),s['small'])]))
                elif typ=='example':
                    e=examples[val];l,r=e['left'],e['right'];lv='v6' if val in ['text_recovery','abstract_regression'] else 'v7'
                    example_start=[Paragraph('Gerçek kayıt · '+l['id'],s['h']),Paragraph('<b>Soru:</b> '+esc(pretty(l['problem']))+'<br/><b>Gold:</b> '+esc(pretty(l['gold'])),s['body'])]
                    hd=['Koşul','Gerçek cevap / son kısım','Kod','Süre (s)']
                    left_answer=pretty(l['answer']);right_answer='√3/2' if val=='text_recovery' else pretty(r['answer'])
                    rows=[[lv+' / '+l['condition'],left_answer,str(l['abstract_code_tokens']),fmt(l['seconds'],3)],['v7 / '+r['condition'],right_answer,str(r['abstract_code_tokens']),fmt(r['seconds'],3)]]
                    story += [KeepTogether(example_start+[render_table(hd,rows,s,width)]),Spacer(1,7)]
                    if val=='text_recovery':story.append(Paragraph('V7 gerçek çözümünden alıntı: “'+esc(r['answer'].split('\n')[0])+'”',s['quote']))
                    story.append(Paragraph('Kayıtlı etiket: sol '+('doğru' if l['saved_label'] else 'yanlış')+', sağ '+('doğru' if r['saved_label'] else 'yanlış')+'. Cevaplar okunur matematik gösterimindedir; uzun çözümde son cevap alınır. Tam UTF-8 yanıtlar: data/paired_examples.json. Seçilmiş örnek; oran tahmini değildir.',s['small']))
            if i==6:
                img=Image(str(figs/'timeline.png'));ratio=img.imageHeight/img.imageWidth;img.drawWidth=width;img.drawHeight=width*ratio
                story += [KeepTogether([img,Paragraph('Sürümler arası doğruluk. 25 ve 100 soruluk paneller ayrı; farkların tümü tek bir bileşene atfedilemez. V7 direct cevap bütçesi artırılmıştır.',s['small'])])]
            if i==10:
                img=Image(str(figs/'code_usage.png'));ratio=img.imageHeight/img.imageWidth;img.drawWidth=width;img.drawHeight=width*ratio
                story += [KeepTogether([img,Paragraph('Kod sayısı ve etkin sözlük. Bu göstergeler daha iyi görev başarısı veya öğrenilmiş semantik anlamına gelmez.',s['small'])])]
            if i==13:
                for name,cap in [('interventions','V7 kontrol dizileri. Aynı soru seti; maskeli HF’nin bilgi erişimi ve otomatik etiket kaynağı farklıdır.'),('quality_cost','Aynı v7 vLLM koşullarında doğruluk ve üretim gecikmesi. Hızlı abstract nokta çok daha düşük doğruluktadır.')]:
                    img=Image(str(figs/f'{name}.png'));ratio=img.imageHeight/img.imageWidth;img.drawWidth=width;img.drawHeight=width*ratio;story += [KeepTogether([img,Paragraph(cap,s['small'])])]
            if i==16:
                story += [Paragraph('Hesaplama oturumlarının özeti',s['h']),render_table(*t['resources'],s,width),Spacer(1,6),Paragraph('Train oturumu trace üretimini, SFT’yi, varsa RL ve hakem beklemesini içerir. Donanım sayaçları yaklaşık 2 saniyelik örneklerdir; saf kernel verimliliği değildir. Pilot başarısız denemesi bu tamamlanan oturum tablosuna eklenmemiştir.',s['small'])]
        doc.build(story,onFirstPage=decor,onLaterPages=decor);lastpages=doc.section_pages
    return lastpages

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);args=p.parse_args();root=args.root.resolve();out=args.output.resolve();a=load(out/'audit.json');register_fonts();figs=make_figures(a,root,out);t=tables(a)
    examples={r['type']:r for r in load(out/'data/paired_examples.json')}
    pdfout=root/'output/pdf';pdfout.mkdir(parents=True,exist_ok=True);mapping={}
    for technical,sections,name,subtitle in [(True,TECH,'abstract-cot-proje-rontgeni-teknik-20261205','Teknik rapor / Matematik, uygulama ve bilimsel geçerlilik'),(False,INTUITIVE,'abstract-cot-proje-rontgeni-sezgisel-20261205','Sezgisel rapor / Fikrin gelişimi, gerçek örnekler ve öğrenilen dersler')]:
        title='Abstract-CoT Proje Röntgeni — '+('Teknik' if technical else 'Sezgisel');write_md(title,sections,t,examples,out/(name+'.md'),a)
        pages=render_pdf(pdfout/(name+'.pdf'),title,subtitle,sections,a,t,examples,figs,technical);mapping[name]=pages
        print('[PDF] Saved',pdfout/(name+'.pdf'))
    (out/'section-page-map.json').write_text(json.dumps(mapping,ensure_ascii=False,indent=2),encoding='utf-8')
    print('[sources] Saved',out)
if __name__=='__main__':main()
