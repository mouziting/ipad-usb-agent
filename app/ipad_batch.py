"""Local client of the same loopback batch engine as Edge."""
import json,re,time,uuid,urllib.request as http
from pathlib import Path
from bridge import console

def batch(plan=None,start=1,job='',command='submit',rev=None,session=None,request_id=None):
    url=console()
    with http.urlopen(url,timeout=4) as page:
        token=re.search(b'nonce="([^"]+)"',page.read()).group(1).decode()
    def post(op,**fields):
        data=json.dumps(dict(op=op,**fields)).encode()
        req=http.Request(url+'/api',data,{'Origin':url,'X-Console':token})
        with http.urlopen(req,timeout=60) as res:r=json.load(res)
        if 'error' in r:raise ValueError(r['error'])
        return r
    if command=='validate':return post(command,plan=plan)
    if command=='current':return post(command)
    if command=='submit':
        r=post(command,plan=plan or {'steps':[{'action':'snapshot'}]},request=request_id or uuid.uuid4().hex,start=start,rev=rev,session=session)
    elif command in ('poll','pause','resume','stop'):r=post(command,job=job,detail=True)
    else:raise ValueError('unsupported command')
    v=r.get('screen') or {}
    return dict(summary=r['summary'],session=v.get('session'),controls=[[e['ref'],e['role'],e['name'],e['value'],e['state'],e['area']] for e in v.get('rows',[]) if not e['hidden']],log=r.get('log',[]),results=r.get('results',[]))

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('file',nargs='?',type=Path)
    p.add_argument('--start',type=int,default=1)
    p.add_argument('--validate',action='store_true')
    p.add_argument('--job',default='')
    p.add_argument('--command',default='submit',choices=['submit','current','poll','pause','resume','stop'])
    a=p.parse_args()
    r=batch(json.loads(a.file.read_text('utf-8-sig')) if a.file else None,a.start,a.job,'validate' if a.validate else a.command)
    if not a.validate and a.command=='submit':
        print(json.dumps(r['summary'],ensure_ascii=False),flush=True)
        while r['summary']['status']=='running':
            time.sleep(.4)
            r=batch(job=r['summary']['job'],command='poll')
    print(json.dumps(r,ensure_ascii=False))
    if r.get('summary') and r['summary']['status'] in ('failed','partial','stopped'):raise SystemExit(1)
