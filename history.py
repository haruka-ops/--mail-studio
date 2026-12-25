import re,ssl,imaplib,html,unicodedata
from email import message_from_bytes,policy
from email.utils import getaddresses,parsedate_to_datetime
from datetime import date,timedelta
def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFD',s.lower()) if not unicodedata.combining(c))
words=[set(x.split()) for x in [
'dear hi hello the with we our your for you would from this engineering development partnership regards vehicle project design team support are have collaboration',
'hola estimado estimada estimados le su sus nuestra nuestro podemos para_el con del los las una ingenieria desarrollo vehiculos colaboracion diseno proyectos saludos equipo gracias usted gustaria nuevos modelos electricos',
'ola prezado prezada prezados voce com nossa nosso sua suas seu uma os as dos das em engenharia desenvolvimento veiculos colaboracao projetos equipe obrigado obrigada gostaria eletricos abraco onibus atenciosamente atuacao podemos_apoiar']]
langs=['英语','西班牙语','葡萄牙语']
holiday=re.compile(r'\b(christmas|xmas|navidad|natal|felices fiestas|boas festas|happy holidays|season.s greetings|happy new year|feliz ano novo|feliz ano nuevo)\b|圣诞')
def detect(s):
    tokens=re.findall('[a-z]+',norm(s))
    scores=[len(set(tokens)&w)+3*int(bool(tokens) and tokens[0] in w and tokens[0] in 'hola ola dear hi hello prezado prezada'.split()) for w in words]
    top,second=sorted(scores,reverse=True)[:2]
    return langs[scores.index(top)] if top>=3 and top-second>=2 else '待确认'
def parse(raw,user):
    m=message_from_bytes(raw,policy=policy.default)
    if user not in {a.lower() for _,a in getaddresses(m.get_all('from',[]))}:return [],[],0,'',False
    def addresses(k):return {a.lower() for _,a in getaddresses(m.get_all(k,[])) if '@' in a}
    to=addresses('to')
    peers=to|addresses('cc')|addresses('bcc')
    stamp=parsedate_to_datetime(str(m['date'])).timestamp()
    subject=str(m.get('subject',''))
    part=m.get_body(preferencelist=('plain','html'))
    txt=''
    if part:
        try:txt=part.get_content()
        except Exception:txt=(part.get_payload(decode=True) or b'').decode('utf8','ignore')
    txt=re.split(r'(?i)<blockquote|-----original message|\n>|\nOn .+ wrote:|\nFrom:|\nDe:',txt)[0]
    txt=html.unescape(re.sub('<[^>]+>',' ',re.sub(r'(?is)<(style|script).*?</\1>',' ',txt)))
    txt=' '.join(txt.split())[:1300]
    lang=detect(txt)
    if lang=='待确认' and len(txt)<50:lang=detect(subject)
    return to,peers,stamp,lang,bool(holiday.search(norm(subject+' '+txt)))
def scan(host,user,secret,folder,subjects):
    labels={};latest={}; sent=set();bad=0
    d=date.today()-timedelta(days=90)
    since=f"{d.day:02}-{'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()[d.month-1]}-{d.year}"
    with imaplib.IMAP4_SSL(host,993,ssl_context=ssl.create_default_context(),timeout=45) as m:
        m.login(user,secret)
        if m.select('"'+folder+'"',readonly=True)[0]!='OK':raise ValueError()
        status,data=m.uid('search',None,'SINCE',since)
        if status!='OK':raise ValueError()
        ids=data[0].split()
        for i in range(0,len(ids),15):
            batch=ids[i:i+15]
            status,items=m.uid('fetch',b','.join(batch),'(BODY.PEEK[]<0.49152>)')
            if status!='OK':raise ValueError()
            blobs=[x[1] for x in items if isinstance(x,tuple)]
            bad+=max(0,len(batch)-len(blobs))
            for raw in blobs:
                try:
                    to,peers,t,lang,iscard=parse(raw,user)
                    title=str(message_from_bytes(raw,policy=policy.default,headersonly=True).get('subject','')).strip().casefold()
                    if title in {v.strip().casefold() for v in subjects if v.strip()}:sent.update(peers)
                    elif iscard:continue
                    else:
                        for p in to:
                            for label,addr in getaddresses(message_from_bytes(raw,policy=policy.default,headersonly=True).get_all('to',[])):
                                if addr.lower()==p and label:labels[p]=label
                            if t>latest.get(p,(0,''))[0]:latest[p]=(t,lang)
                except Exception:bad+=1
    return {p:v[1] for p,v in latest.items()},sent,bad,sorted([(p,v[0]) for p,v in latest.items()],key=lambda x:-x[1]),labels
