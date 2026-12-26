import base64,io,json,msvcrt,os,re,subprocess,sys,tempfile,time
from pathlib import Path
from contextlib import contextmanager
from PIL import Image

HERE=Path(__file__).resolve().parent
WORK=HERE.parent/'work'
HOST='127.0.0.1:18736'
URL='http://'+HOST
PY=WORK/'v/Scripts/python.exe'
PROFILES={'ipad':HERE/'ipad.py'}
@contextmanager
def exclusive():
    with (WORK/'tablet.lock').open('a+b') as f:
        for _ in range(300):
            try: msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1); break
            except OSError: time.sleep(.1)
        else: raise ValueError('设备忙，请稍后刷新')
        try: yield
        finally: msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)

class DeviceTimeout(ValueError): pass

def invoke(args,timeout):
    try:
        return subprocess.run(args,cwd=WORK,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout,creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise DeviceTimeout("USB 操作超时，结果未知。请刷新核对，勿重复操作。")

def call(*args):
    # Run the normal CLI directly. No intermediate child left holding pipes after a timeout.
    if args[0] in ('start','point','drag','double_tap','long_press','flick'):
        p=invoke([PY,PROFILES['ipad'],*args],100 if args[0]=='start' else 45)
    else:
        exe=WORK/'iph/iph.exe'
        target=(WORK/'target.txt').read_text(encoding='utf-8-sig').strip()
        os.environ.update(IPH_STATE_DIR=str(WORK/'state'),IPH_CONFIG_DIR=str(WORK/'config'))
        p=invoke([exe,'devices'],6)
        if args[0]!='devices':
            if not any(d['udid']==target and d['connection']=='usb' and d['paired'] for d in json.loads(p.stdout)['devices']):
                raise ValueError('请插上已配对的 iPad 并解锁')
            cli=[exe,'--udid',target]
            if args[0]=='read':
                try:
                    p=invoke([*cli,*args],9 if '--raw' in args else 5)
                    if json.loads(p.stdout).get('state')=='pending': raise DeviceTimeout('等待控件树')
                except DeviceTimeout:
                    invoke([*cli,'stop'],3)
                    p=invoke([*cli,*args],10)
            else:
                p=invoke([*cli,*args],13 if '--no-wait' in args else 15 if args[0]=='launch' else 40)
    try: r=json.loads(p.stdout)
    except ValueError:
        err=p.stderr.decode('utf8','replace')
        if 'rotation' in err: raise ValueError('方向或缩放未校准，请恢复原横屏或用控件操作')
        if 'unavailable over USB' in err: raise ValueError('请插上已配对的 iPad 并解锁')
        raise ValueError('连接失败，请解锁后重新连接')
    if r.get('state')=='pending': raise ValueError('控件暂不可用，请按需截图')
    if not r.get('ok'):
        raise ValueError(str(r.get('error',{}).get('message','请重新读取屏幕，勿重复发送'))[:240])
    return r

def perform(op,value='',points=None,quick=False):
    if op=='status':
        target=(WORK/'target.txt').read_text(encoding='utf-8-sig').strip()
        dev=next((d for d in call('devices')['devices'] if d['udid']==target and d['connection']=='usb'),{})
        return {k:dev.get(k) for k in ('model','ios_version','connection','paired','state')}
    if op=='start':
        r=call('start')
        failed=[c['check'] for c in r['checks'] if c['required'] and c['status']!='ok' and c['check']!='touch_input']
        if failed: raise ValueError('请解锁并检查 '+','.join(failed))
        return {'connection':r['connection']}
    if op=='screen':
        with tempfile.TemporaryDirectory(dir=WORK) as tmp:
            path=Path(tmp)/'frame.png'
            call('screenshot','-o',str(path))
            with Image.open(path) as im:
                w,h=im.size
                im.thumbnail((1590,1590))
                buf=io.BytesIO()
                im.convert('RGB').save(buf,'JPEG',quality=88)
                return {'jpeg':base64.b64encode(buf.getvalue()).decode(),'width':w,'height':h}
    if op=='read':
        r=call('read')
        return {'apps':r.get('apps'),'screen':r.get('screen'),'elements':[{k:e[k] for k in ('role','label','value','frame','focused','selected','enabled') if k in e} for e in r['elements'] if e.get('role')!='key' and (not value or value.casefold() in str(e).casefold())][:120]}
    if not isinstance(value,str) or len(value)>1500 or '\0' in value: raise ValueError('参数无效')
    if op=='drag':op='flick'
    if op in ('up','down') and value and not value.startswith('-'): args=['scroll',op,'--ax-at',value]
    elif op=='home': args=['button','home']
    elif op=='launch' and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.\-]+',value): args=['launch',value]
    elif op=='press' and value and not value.startswith('-'): args=['tap',value,'--ax']
    elif op=='key' and value in ('return','esc','backspace','tab','cmd+a'): args=['key',value]
    elif op=='type' and value: args=['type','--',value]
    elif op in ('point','flick') and isinstance(points,list) and len(points)==(2 if op=='point' else 4):
        args=[op,*[str(float(x)) for x in points]]
    else: raise ValueError('无效操作或参数')
    if quick and op=='press': args.append('--no-wait')
    r=call(*args)
    return {k:r[k] for k in ('outcome','sent','screen_changed','warning','value_changed','foreground','clipboard_restored','ax_accepted','note') if k in r}


def run(op,value='',points=None):
    with exclusive():
        return perform(op,value,points)

def step(action='read',value='',points=None,filter_text=''):
    """One USB transaction. Reuse iph's observation only directly after a command."""
    if action not in ('read','press','launch','home','type','key','up','down','point','drag'):
        raise ValueError('未知指令')
    t=time.monotonic()
    with exclusive():
        result={}
        if action!='read':
            try:
                result=perform(action,value,points,True)
            except DeviceTimeout as err:
                result={'outcome':'unknown','warning':str(err),'retry_input':False,'note':'请核对当前界面'}
        try:
            if result.get('note') and action=='press':
                invoke([WORK/'iph/iph.exe','--udid',(WORK/'target.txt').read_text(encoding='utf-8-sig').strip(),'stop'],3)
            r=call('read','--app',*(['--max-age','650'] if result and not result.get('note') else []))
        except ValueError as err:
            if not result: raise
            return dict(result,observe_error=str(err),controls=[],retry_input=False)
        rows=[]
        total=0
        for e in r.get('elements',[]):
            label=e.get('label') or ''
            val=str(e.get('value') or '')
            role=e['role']
            if role in ('application','key') or not (label or val): continue
            total+=1
            if filter_text.casefold() not in (label+' '+val+' '+role).casefold():continue
            row=[role,label,val,','.join(k for k in ('focused','selected') if e.get(k))+(' disabled' if not e.get('enabled',True) else '')]
            while not row[-1]:row.pop()
            rows.append(row)
        return dict(result,app=next(iter(r.get('apps',[])),{}).get('bundle_id'),controls=rows[:120],
                    total=total,omitted=len(rows[120:]),ms=round(1000*(time.monotonic()-t)))

def console(edge=False):
    import http.client
    def ready():
        try:
            c=http.client.HTTPConnection(HOST,timeout=1)
            c.request('GET','/health')
            return c.getresponse().read()==b'ipad-console-v1'
        except OSError: return False
    if not ready():
        subprocess.Popen([PY.with_name('pythonw.exe'),HERE/'web.py'],cwd=HERE,creationflags=subprocess.CREATE_NO_WINDOW,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(40):
            time.sleep(.2)
            if ready(): break
        else: raise ValueError('控制台启动失败，检查端口 18736')
    if edge:
        exe=Path(os.environ['ProgramFiles(x86)'])/'Microsoft/Edge/Application/msedge.exe'
        subprocess.Popen([exe,URL],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return URL

if __name__=='__main__': print(console(True))



