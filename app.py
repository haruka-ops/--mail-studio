from pathlib import Path
import os,sys,subprocess,sqlite3,ssl,smtplib,html,re,time
from email.message import EmailMessage
from email.utils import make_msgid,formatdate
import streamlit as st,pandas as pd
from history import scan,langs,detect
cloud=not (os.environ.get("MAIL_STUDIO_LOCAL")=="1")
from contextlib import contextmanager
@contextmanager
def db():
    if cloud:
        if "_db" not in st.session_state:
            st.session_state["_db"]=sqlite3.connect(":memory:",check_same_thread=False)
        with st.session_state["_db"] as conn:
            yield conn
        return
    folder=Path.home()/'.mail-studio'
    folder.mkdir(mode=0o700,exist_ok=True)
    conn=sqlite3.connect(folder/'local.sqlite3',timeout=10)
    try:
        with conn:yield conn
    finally:conn.close()
st.set_page_config(page_title='Mail Studio',layout='wide')
st.title('Mail Studio · 多语言邮件工作台')
if cloud:
    st.info("云端会话 · 草稿、联系人和防重记录仅在当前会话中保留。刷新或断线可能丢失，请勿重复发送。")
    st.caption("可先使用虚构示例测试语言识别，不用登录邮箱。")
    examples=["Hi Alex, we would like to discuss our new project.","Hola, queremos hablar con su equipo de ingeniería.","Olá, gostaria de conversar com sua equipe sobre novos projetos."]
    with st.expander("试用语言识别",expanded=True):
        sample=st.selectbox("选择示例",examples)
        snippet=st.text_area("输入非敏感文本",sample,height=80)
        st.write("识别结果",detect(snippet))
import hashlib,json,io
from PIL import Image
with db() as c:
    c.execute('create table if not exists mail_drafts(title text primary key,content text,photo blob)')
    c.execute('create table if not exists mail_runs(campaign,owner,peer,status,primary key(campaign,owner,peer))')
    initial={lang:['','',''] for lang in langs}
    blank={l:['','',v[2]] for l,v in initial.items()}
    c.execute('insert or ignore into mail_drafts values(?,?,NULL)',('自定义邮件',json.dumps([blank,'无图片',True,True])))
    titles=[r[0] for r in c.execute('select title from mail_drafts order by rowid desc')]
titles.remove('自定义邮件')
titles.insert(0,'自定义邮件')
if 'next_title' in st.session_state:st.session_state.active=st.session_state.pop('next_title')
campaign=st.selectbox('当前活动 · 每个活动独立防重，近90天同主题也会排除，切换前请保存',titles,key='active')
with db() as c:
    content,saved=c.execute('select content,photo from mail_drafts where title=?',(campaign,)).fetchone()
defaults,kind,withtext,withname=json.loads(content)
with st.expander('＋ 新建活动或复用现有模板',expanded=True):
    st.caption('每轮新群发请新建活动，避免沿用上次的发送记录。')
    title=st.text_input('新活动名称，例如 2027 元旦').strip()
    clone=st.checkbox('复制当前活动已保存的文案和图片')
    if st.button('创建并切换',disabled=not title or title in titles):
        empty={l:['','',v[2]] for l,v in initial.items()}
        with db() as c:
            c.execute('insert into mail_drafts values(?,?,?)',(title,content if clone else json.dumps([empty,'无图片',True,True]),saved if clone else None))
        st.session_state.next_title=title
        st.rerun()
key=campaign+'|'
left,right=st.columns(2)
with left:
    modes=['无图片','正文内嵌','图片附件']
    mode=st.radio('图片方式',modes,index=modes.index(kind),horizontal=True,key=key+'mode')
    inline=mode=='正文内嵌'
    upload=st.file_uploader('替换图片 · JPG / PNG，上传后请选择内嵌或附件',type=['jpg','jpeg','png'],key=key+'file')
    photo=upload.getvalue() if upload else saved
    card=photo if mode!='无图片' else None
    if card:
        try:
            with Image.open(io.BytesIO(card)) as im:
                subtype={'PNG':'png','JPEG':'jpeg'}[im.format]
                im.verify()
        except Exception:
            st.error('图片无法读取，请重新上传。')
            st.stop()
        st.image(card,width=380)
    elif photo:st.caption('已保留图片，本次不发送。')
    elif mode!='无图片':st.warning('需要上传图片。')
    usebody=st.checkbox('包含正文',value=withtext,key=key+'body')
    usename=st.checkbox('自动添加多语言称呼',value=withname,key=key+'name')
with right:
    st.caption('按语言编辑。正文不必重复写称呼和署名，署名可清空。')
    draft={}
    for l,tab in zip(langs,st.tabs(langs)):
        with tab:
            t,b,f=defaults[l]
            draft[l]=[st.text_input('主题',t,key=key+l+'t').strip(),st.text_area('正文',b,height=155,key=key+l+'b',disabled=not usebody).strip(),st.text_area('落款',f,key=key+l+'f').strip()]
payload=json.dumps([draft,mode,usebody,usename])
dirty=payload!=content or photo!=saved
if st.button('保存到当前会话' if cloud else '保存图片与文案到本机',type='primary'):
    with db() as c:c.execute('update mail_drafts set content=?,photo=? where title=?',(payload,photo,campaign))
    dirty=False
    st.success('已保存到当前会话。' if cloud else '已保存，可在下次打开时继续使用。')
if dirty:st.info('修改尚未保存。可先预览，保存后再批量发送。')
templates={l:(t,b if usebody else '',sig) for l,(t,b,sig) in draft.items()}
valid={l for l,(t,b,sig) in templates.items() if t and (b or card) and (mode=='无图片' or card)}
revision=hashlib.sha256(campaign.encode()+payload.encode()+(card or b'')).hexdigest()

def greet(lang,name):
    if not usename:return ""
    return {'英语':f'Hi {name},' if name else 'Hello,','西班牙语':f'Hola, {name}:' if name else 'Hola:','葡萄牙语':f'Olá, {name}!' if name else 'Olá!'}[lang]
def letter(peer,name='',lang='英语'):
    subject,body,sig=templates[lang]
    m=EmailMessage()
    m['From']=user
    m['To']=peer
    m['Subject']=subject
    m['Date']=formatdate(localtime=True)
    m['Message-ID']=make_msgid(domain=user.split('@')[-1])
    greeting=greet(lang,name)
    if lang not in valid:raise ValueError('模板不完整')
    if not inline:
        m.set_content('\n\n'.join(x for x in [greeting,body,sig] if x))
        if card:m.add_attachment(card,maintype='image',subtype=subtype,filename='image.'+subtype)
        return m
    filename='image.'+subtype
    cid='card'+os.urandom(6).hex()+'@mail.invalid'
    def fmt(x):return html.escape(x).replace('\n','<br>')
    page=f'<html><body><div style="max-width:600px;font:16px/1.55 Arial,sans-serif;color:#17324c"><p>{fmt(greeting)}</p><p>{fmt(body)}</p><img src="cid:{cid}" width="600" style="display:block;width:100%;max-width:600px;height:auto" alt="{fmt(subject)}"><p>{fmt(sig)}</p></div></body></html>'
    m.set_content(page.replace('<p></p>',''),subtype='html',charset='utf-8',cte='base64')
    m.add_related(card,maintype='image',subtype=subtype,cid='<'+cid+'>',filename=filename,disposition='inline',cte='base64')
    m.set_param('type','text/html')
    pic=m.get_payload()[1]
    pic.set_param('name',filename)
    pic['Content-Location']=filename
    return m
a,b=st.columns(2)
with a:
    preview=st.selectbox('预览和自测语言（客户按各自历史自动选择）',langs)
    st.write(templates[preview][0])
    st.text(greet(preview,'Alex'))
    st.text(templates[preview][1])
    if inline and card:st.image(card,width=340)
    st.text(templates[preview][2])
    if preview not in valid:st.warning('请填写主题，并提供正文或图片。')
with b:
    if cloud:
        st.warning("仅在信任此服务且获得邮箱使用许可时连接。授权码、收件人和邮件内容会经过云服务器。请选择本地版处理敏感数据。")
        if not st.checkbox("我了解云端处理方式，需要连接自己的邮箱"):
            st.stop()
    user=st.text_input('发件邮箱','').strip().lower()
    secret=st.text_input('网易客户端授权码（仅本次会话）',type='password')
    smtp=st.selectbox('请按网易后台核对 SMTP · SSL 465',['smtphz.qiye.163.com','smtp.qiye.163.com'])
    host=st.selectbox('IMAP · SSL 993',['imaphz.qiye.163.com','imap.qiye.163.com'])
    folder=st.text_input('已发送文件夹','Sent')
    ready=bool(secret and re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',user))
    binding=(host,user,folder,campaign,tuple(v[0] for v in templates.values()))
    st.caption('只读近90天已发送邮件，每封取前48KB用于判断语言，不保存正文、不调用外部AI。')
    if st.button('同步并识别语言 · 排除重复主题',disabled=not ready):
        try:
            st.session_state.pop('snapshot',None)
            assert re.fullmatch(r'[\w .-]+',folder)
            lookup,blocked,bad,records,labels=scan(host,user,secret,folder,binding[-1])
            st.session_state.snapshot=(binding,lookup,blocked,bad,time.time(),records,labels)
            st.success(f'识别到 {len(records)} 个直接收件地址')
        except Exception:st.error('同步失败，请检查授权码和文件夹。')
def connect():
    s=smtplib.SMTP_SSL(smtp,465,timeout=30,context=ssl.create_default_context())
    s.login(user,secret)
    return s
with b:
    if st.button('仅给自己发测试',disabled=not ready or preview not in valid):
        try:
            with connect() as s:s.send_message(letter(user,'Alex',preview))
            st.session_state.test=(smtp,user,revision)
            st.success('测试已提交，请检查收件箱。')
        except Exception:st.error('请检查 SMTP 地址、授权码及收件箱。')
with db() as c:
    done=dict(c.execute('select peer,status from mail_runs where campaign=? and owner=?',(campaign,user)))
def identify(p):
    local=p.split('@')[0]
    blocked=set('info sales team support service contact office admin marketing hello hr business export customer general purchasing mail reception press technical noreply procurement engineering accounts operations atendimento compras comercial'.split())
    def valid(x):
        return len(x)>1 and x.lower() not in blocked and bool(re.fullmatch(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*",x))
    def pretty(x):return x.title() if x.isupper() or x.islower() else x
    for label,src in [(labels.get(p),'邮件显示名')]:
        label=(label or '').strip()
        if not label or '@' in label or label.lower()==local or local in blocked:continue
        label=re.split(r'\s+[|/–-]\s+|\s*\(',label)[0]
        bits=re.sub(r'^(?:Mr|Ms|Dr|Mrs|Prof)\.?\s+','',label.split(',')[-1].strip(),flags=re.I).split()
        if bits and valid(bits[0]) and all(b.lower() not in blocked for b in bits):
            return pretty(bits[0]),src
    parts=re.split('[._]',local)
    if len(parts)==2 and all(valid(b) for b in parts):return pretty(parts[0]),'邮箱推测，请核对'
    return '','未确认，通用问候'
snap=st.session_state.get('snapshot')
if not snap or snap[0]!=binding:
    st.info('请先同步并识别语言。')
    st.stop()
_,lookup,blocked,bad,version,records,labels=snap
if bad:st.warning(f'有 {bad} 次邮件解析跳过，请核对遗漏或重复。')

if blocked:
    with st.expander('检测到相同主题，已排除'):st.write(sorted(blocked))
rows=[]
for p,t in records:
    if p in blocked or p in done or not re.fullmatch(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}",p) or p==user or p.split('@')[1]==user.split('@')[-1] or re.search('no[._-]?reply|mailer-daemon|postmaster|unsubscribe|bounce|notification|do[._-]?not[._-]?reply',p):continue
    name,source=identify(p)
    rows.append({'发送':False,'邮箱':p,'语言':lookup.get(p,'待确认'),'称呼（可空）':name,'来源':source,'邮件显示名':labels.get(p,''),'最近发信':time.strftime('%Y-%m-%d',time.localtime(t))})
st.subheader(f'历史外部联系人 · {len(rows)} 个候选地址')
st.caption('仅列出已发送邮件的外部直接收件人。请排除非客户、退订、退信及已祝福的人。空称呼使用对应语言的通用问候。每封仅一个收件人。网易已发送目录可能不留副本。')
if done:st.write(done)
if not rows:st.stop()
bulk=st.checkbox('勾选已识别语言的候选人（请复核，可能含非客户）')
for r in rows:r['发送']=bulk and r['语言'] in valid
df=st.data_editor(pd.DataFrame(rows),column_config={'语言':st.column_config.SelectboxColumn('语言',options=langs+['待确认'],required=True)},disabled=['邮箱','来源','邮件显示名','最近发信'],hide_index=True,key='list'+campaign+user+str(version)+str(bulk)+str(len(rows)))
chosen=df[df['发送']].to_dict('records')
def clean(r):
    v=r['称呼（可空）']
    return '' if pd.isna(v) else str(v).strip()
if any(r['语言'] not in valid for r in chosen):
    st.warning('请确认语言和对应模板均已填写，或取消勾选。')
    st.stop()
if chosen:
    st.write('实际发信抬头')
    st.dataframe([{'邮箱':r['邮箱'],'抬头':greet(r['语言'],clean(r)),'主题':templates[r['语言']][0]} for r in chosen],hide_index=True)
review=hashlib.sha256(repr((user,chosen)).encode()).hexdigest()
ok=st.checkbox('已核对测试邮件和所选语言文案，并检查名单，确认向勾选的客户逐封发送',key='confirm'+revision+review)
if st.button(f'发送 {len(chosen)} 封',disabled=not (not dirty and ready and ok and chosen and st.session_state.get('test')==(smtp,user,revision))):
    try:
        with connect() as s:
            for r in chosen:
                p=r['邮箱']
                msg=letter(p,clean(r),r['语言'])
                with db() as c:
                    if not c.execute("insert or ignore into mail_runs values(?,?,?,'结果待核对')",(campaign,user,p)).rowcount:continue
                s.send_message(msg)
                with db() as c:c.execute("update mail_runs set status='服务器已接收' where campaign=? and owner=? and peer=?",(campaign,user,p))
                st.success(p+' 已提交')
                time.sleep(1)
        st.rerun()
    except Exception:st.error('发送暂停。请核对发送结果，待核对地址不会自动重发。')
