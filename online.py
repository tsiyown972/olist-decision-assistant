"""Single-worker public adapter for the Olist analysis engine."""
from collections import deque
import importlib.util
import os
from pathlib import Path
import secrets
import shutil
import tempfile
import time

from flask import Flask, request, session, jsonify, Response, abort
from itsdangerous import URLSafeSerializer
from analysis import run
from diagnosis import respond, report
from routing import live
from metrics import db

app = Flask(__name__, static_folder=None)
app.config.update(SECRET_KEY=secrets.token_hex(32), MAX_CONTENT_LENGTH=24576,
                  SESSION_COOKIE_SECURE=True, SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SAMESITE='Lax')
signer = URLSafeSerializer(app.secret_key, salt='question')
key = os.getenv('DEEPSEEK_API_KEY','').strip()
model = live(os.getenv('DEEPSEEK_MODEL','deepseek-flash'),key) if key else None
root = Path(tempfile.mkdtemp(prefix='olist-visitors-'))
visitors = {}
calls = deque()
traffic = deque()

def module(name):
    spec = importlib.util.spec_from_file_location(name, name+'.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def workspace():
    now=time.monotonic()
    for sid,w in list(visitors.items()):
        if now-w.last>3600 and not w.active:
            shutil.rmtree(w.task.folder,ignore_errors=True)
            visitors.pop(sid)
    sid=session['sid']
    if sid not in visitors:
        if len(visitors)>=200:
            abort(429)
        w=module('center')
        w.task=module('task7')
        w.task.folder=root/sid
        w.used=deque()
        w.budget=deque()
        visitors[sid]=w
    visitors[sid].last=now
    return visitors[sid]

def allow(bucket,maximum,seconds):
    now=time.monotonic()
    while bucket and bucket[0]<now-seconds:
        bucket.popleft()
    if len(bucket)>=maximum:
        return False
    bucket.append(now)
    return True

@app.after_request
def finish(response):
    response.headers.update({'Cache-Control':'no-store','Referrer-Policy':'no-referrer',
                             'X-Frame-Options':'DENY','X-Content-Type-Options':'nosniff'})
    return response

@app.get('/healthz')
def health():
    return 'ready'

@app.get('/')
@app.get('/tasks')
@app.get('/explore')
@app.get('/research')
@app.get('/monthly')
@app.get('/dashboard.html')
@app.get('/monthly.html')
@app.get('/delivery.html')
@app.get('/review/index.html')
def page():
    if 'sid' not in session:
        session.update(sid=secrets.token_hex(18),nonce=secrets.token_hex(20))
    name={'/':'assistant.html','/tasks':'tasks.html','/explore':'explore.html',
          '/research':'delivery.html','/monthly':'monthly.html'}.get(request.path,request.path[1:])
    html=Path(name).read_text('utf8')
    if request.path in ('/tasks','/explore','/research'):
        html=html.replace('<div class="stage">','<div class="stage"><a href="/dashboard.html">返回经营看板 ↗</a>')
        html=html.replace('报告将保存到本机 runs 文件夹。','批准后即可下载报告，请及时保存。').replace("已保存到 runs/","可下载报告：")
        html=html.replace('本地数据库 · 不调用付费模型','订单数据库 · 会话任务临时保存，请及时下载').replace('本地规则生成计划','生成分析计划')
        html=html.replace('本机','当前会话')
    html=html.replace('SESSION_TOKEN',session['nonce']).replace('APP_MODE','DeepSeek 辅助分析' if model else '订单数据库问答')
    return Response(html,mimetype='text/html')

@app.post('/ask')
@app.post('/jobs')
@app.post('/diagnose')
def api():
    if not session.get('sid') or session.get('nonce')!=request.headers.get('X-Session') or not request.is_json:
        return jsonify(error='会话已过期，请刷新页面。'),403
    p=request.get_json()
    if not isinstance(p,dict):
        abort(400)
    w=workspace()
    try:
        if request.path=='/jobs':
            if p.get('op') in ('create','resume'):
                if sum(len(x.active) for x in visitors.values())>=2 or not allow(traffic,100,60):
                    return jsonify(error='分析任务较多，请稍后再试。')
                if p['op']=='create' and len(list(w.task.folder.glob('*.json')))>=20:
                    return jsonify(error='本次会话已有 20 个任务，请先下载所需报告。')
            return jsonify(w.handle(p))
        if not allow(w.used,40,60) or not allow(traffic,100,60):
            return jsonify(error='请求较多，请稍后再试。',text='请求较多，请稍后再试。'),429
        if request.path=='/diagnose':
            result=report(p['m'],p.get('c'),p.get('s'))
            result['sql']=[]
            return jsonify(result)
        q=p['q'].strip()
        if not 0<len(q)<=180:
            raise ValueError('问题长度应在 1 至 180 字之间')
        state=signer.loads(p['context']) if p.get('context') else {}
        def planner(ctx):
            if not allow(w.budget,6,3600) or not allow(calls,40,86400):
                raise RuntimeError('quota')
            return model(ctx)
        result=respond(q,state,run,planner if model else None)
        fallback=result.get('fallback')
        answer=result['text']
        if fallback:
            answer=answer.partition('\n')[2] or answer
        source='模型暂不可用，已用数据库重算' if fallback else ('DeepSeek 选取分析维度 · 数据库核算' if result.get('calls') else '数据库查询')
        return jsonify(text=answer,context=signer.dumps(result.get('state') or {}),
                       evidence=result.get('evidence',[]),source=source,
                       status=result.get('status'),steps=result.get('steps',[]))
    except (ValueError,KeyError,TypeError) as exc:
        msg=str(exc) if request.path=='/jobs' and isinstance(exc,ValueError) else '请核对月份和查询条件后重试。'
    except Exception:
        msg='无法完成核对，请刷新后重试。'
    return jsonify(error=msg,text=msg)

if __name__=='__main__':
    from wsgiref.simple_server import make_server
    app.config['SESSION_COOKIE_SECURE']=False
    make_server('127.0.0.1',int(os.getenv('PORT','8779')),app).serve_forever()
