"""Local-only diagnostic: manually inspect AUT food transfer, never submits anything."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl
from playwright.sync_api import sync_playwright, Error

HOST='food.aut.ac.ir'
URL='https://'+HOST+'/ReserveTransfer'
OUT=Path(__file__).resolve().parent/'transfer-schema.json'
# Allow only ordinary identifiers; exclude data-bearing values, including numeric IDs.
def name(value):
    return value if isinstance(value,str) and len(value)<=80 and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.\[\]-]*',value) and not re.search(r'\d{5,}',value) else '[redacted]'

def route(url):
    u=urlsplit(url)
    if u.scheme!='https' or u.netloc!=HOST:return None
    parts=[name(p) for p in u.path.split('/') if p]
    return {'path':'/'+ '/'.join(parts),'query_keys':sorted({name(k) for k,v in parse_qsl(u.query,keep_blank_values=True)})}

def request_keys(req):
    try:
        content_type=req.headers.get('content-type','').split(';')[0]
        if content_type=='application/x-www-form-urlencoded':
            return sorted({name(k) for k,v in parse_qsl(req.post_data or '',keep_blank_values=True)})
        if content_type=='application/json':
            obj=req.post_data_json
            return sorted({name(k) for k in obj}) if isinstance(obj,dict) else []
        if content_type=='multipart/form-data':
            return sorted({name(k) for k in re.findall(r'Content-Disposition: form-data; name="([^"\r\n]+)"',req.post_data or '')})
    except Exception:pass
    return []

DOM=r'''() => {
 const fields = el => ({tag:el.tagName.toLowerCase(),type:el.type||'',name:el.getAttribute('name')||'',id:el.id||'',required:el.required===true,disabled:el.disabled===true,options:el.tagName==='SELECT'?el.options.length:undefined});
 return {forms:[...document.forms].map(f=>({action:f.action,method:f.method,fields:[...f.elements].map(fields)})),
   controls:[...document.querySelectorAll('input,select,textarea,button')].filter(el=>!el.form).map(fields),
   scripts:[...document.scripts].filter(s=>s.src).map(s=>s.src)};
}'''

def clean_fields(fields):
    return [{**{k:name(f[k]) for k in ('tag','type','name','id') if f.get(k)},'required':bool(f.get('required')),'disabled':bool(f.get('disabled')),**({'options':f['options']} if isinstance(f.get('options'),int) else {})} for f in fields]

def main():
    report={'schema_version':1,'pages':[],'requests':[],'responses':[]}
    def save():OUT.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    def add(section,item):
        if item not in report[section] and len(report[section])<400:
            report[section].append(item);save()
    def on_request(req):
        r=route(req.url)
        if r and req.resource_type in ('document','xhr','fetch') and not re.search(r'login|logout|account|cas',r['path'],re.I):
            add('requests',{**r,'method':req.method,'field_names':request_keys(req)})
    def on_response(resp):
        r=route(resp.url)
        if r and resp.request.resource_type in ('document','xhr','fetch') and not re.search(r'login|logout|account|cas',r['path'],re.I):
            add('responses',{**r,'method':resp.request.method,'status':resp.status})
    print('A separate browser opens. Sign in yourself. Open Reserve Transfer. No action is submitted by this tool.')
    print('Inspect the form and steps. Only if you already intend to transfer a meal, complete it manually. Close the browser to finish.')
    save()
    with sync_playwright() as p:
        for channel in ("chrome", "msedge", None):
            try:
                browser=p.chromium.launch(channel=channel,headless=False)
                break
            except Error:
                continue
        else:
            raise RuntimeError("Chrome / Edge / Chromium not found")
        context=browser.new_context()
        context.on('request',on_request);context.on('response',on_response)
        page=context.new_page()
        try:
            page.goto(URL,wait_until='commit',timeout=35000)
        except Error:pass
        try:
            while browser.is_connected() and context.pages:
                for tab in context.pages:
                    for frame in tab.frames:
                        r=route(frame.url)
                        if not r or not re.search(r'reservetransfer',r['path'],re.I):continue
                        try:
                            d=frame.evaluate(DOM)
                            add('pages',{**r,'forms':[{'action':route(f['action']),'method':name(f['method']),'fields':clean_fields(f['fields'])} for f in d['forms']], 'controls':clean_fields(d['controls']), 'scripts':[x for s in d['scripts'] if (x:=route(s))]})
                        except Error:pass
                if context.pages:context.pages[0].wait_for_timeout(1200)
        except (Error,KeyboardInterrupt):pass
        finally:
            save()
            if browser.is_connected():browser.close()
    print('Saved:',OUT)

if __name__=='__main__':main()
