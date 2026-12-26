"""V0.2 USB observation and action primitives. No arbitrary CLI pass-through."""
import base64, collections, io, json, math, secrets, tempfile, threading, time
from pathlib import Path
import regex as re
from PIL import Image,ImageChops,ImageStat
import bridge as b

clock=time.monotonic
def ms(t):return round(1000*(clock()-t))
def require(ok,why):
    if not ok: raise ValueError(why)
def point(e):
    x,y,w,h=e['box']
    return x+w/2,y+h/2
def key(e):
    return (e['role'],e['name'],e['area'],e.get('identifier'),e['parentName'])
def signature(e):return (e['name'],e['value'],e['state'])
def ui_text(e):return ' · '.join(x for x in [e['name'],e['value']] if x)
def selector(e):
    fields=['id='+e['id'],'role='+e['role']]
    if e['name']:fields.append('label='+json.dumps(e['name'],ensure_ascii=False))
    return ' '.join(fields)

class Surface:
    def __init__(self):
        self.rev=0;self.next_ref=0
        self.history=collections.OrderedDict()
        self.current=None
        self.raw={}
        self.frames=collections.OrderedDict()
        self.generation=secrets.token_hex(5)
    def observe(self,full=False,cached=False):
        t=clock()
        d=b.call('read',*(['--all','--raw','--full'] if full else ['--max-age','650'] if cached else []))
        require('elements' in d,'控件树未返回，请刷新')
        if full:require(all('raw' in x for x in d['elements']),'诊断读取超时，请重试')
        read=ms(t)
        out=self.parse(d,full)
        out['timing']={'read_ms':read,'iph_ms':d.get('elapsed_ms'),'parse_ms':ms(t)-read}
        return out
    def parse(self,d,full=False):
        self.rev+=1
        app=next(iter(d.get('apps',[])),{})
        raw={e['id']:e for e in d['elements']}
        dims=d.get('screen',{})
        width=dims.get('width') or 1590
        height=dims.get('height') or 1192
        refs={k:'e'+str(i) for i,k in enumerate(raw,self.next_ref+1)}
        self.next_ref+=len(raw)
        rows=[]
        for i,x in raw.items():
            f=x.get('frame') or {}
            box=[f.get(k,0) for k in ('x','y','w','h')]
            area='左侧' if box[0]+box[2]/2<width*.21 else '主区'
            state=[s for s in ('focused','selected') if x.get(s)]
            if not x.get('enabled',True):state.append('disabled')
            if not x.get('on_screen',True):state.append('offscreen')
            label=x.get('label') or ''
            val=str(x.get('value') if x.get('value') is not None else '')
            role=x['role']
            if role=='switch':state.append({'1':'开','0':'关'}.get(val,val))
            pid=x.get('pid')
            if pid!=app.get('pid'):state.append('system')
            hidden='root' if role=='application' else 'keyboard' if role=='key' else 'offscreen' if 'offscreen' in state else 'system' if 'system' in state else ''
            parent=x.get('parent')
            rows.append(dict(ref=refs[i],id=i,role=role,name=label,value=val,box=box,area=area,
                 state=' '.join(state),parent=refs.get(parent,''),parentName=raw.get(parent,{}).get('label',''),
                 depth=x.get('depth',0),identifier=x.get('identifier'),pid=pid,hidden=hidden,
                 active=not any(s in state for s in ('disabled','offscreen','system')) and role not in ('application','header') and bool(f)))
        visible=[e for e in rows if not e['hidden']]
        headers=[e['name'] for e in sorted(visible,key=lambda x:x['box'][1]) if e['role']=='header' and e['area']=='主区']
        view=headers[0] if headers else ''
        # Menus frequently replace the entire foreground tree. Never claim a modal from an arbitrary title.
        popup=next((e['name'] for e in visible if '关闭关联菜单' in e['name'] or e['role'] in ('dialog','alert')), '')
        if not popup and any(e['name']=='取消' for e in visible) and any(e['name'] in ('添加','完成','存储') for e in visible):
            popup='疑似 '+(view or '浮层')
        def heading(e):return e['name'] or e['value'] or e['role']
        focus=[heading(e) for e in visible if 'focused' in e['state']]
        screen=dict(rev=self.rev,session=self.generation,app=app.get('name') or '',bundle=app.get('bundle_id'),pid=app.get('pid'),
            view=view,popup=popup,focus=focus,selected=sum('selected' in e['state'] for e in visible),
            width=width,height=height,rows=rows,full=full,counts=dict(collections.Counter(e['hidden'] or 'compact' for e in rows)))
        old=self.current or {}
        before={x['id']:x for x in old.get('rows',[]) if not x['hidden']}
        delta={'added':[],'removed':[],'changed':[]}
        for e in visible:
            a=before.pop(e['id'],None)
            if not a:delta['added'].append(e['ref']);e['change']='+'
            elif signature(e)!=signature(a) or e['role']!=a['role']:
                delta['changed'].append([e['ref'],heading(a),a['value'],a['state']]);e['change']='~'
        delta['removed']=[heading(a) for a in before.values()]
        for k in ('view','bundle','popup','focus'):
            if old.get(k)!=screen[k]:delta[k]=[old.get(k),screen[k]]
        screen['diff']=delta
        self.history[self.rev]=screen
        if len(self.history)>40:self.history.popitem(last=False)
        self.raw=raw
        self.observed_at=clock()
        self.current=screen
        return screen
    def byref(self,ref,rev,session):
        require(session==self.generation and rev in self.history,'引用版本已失效，请刷新')
        old=self.history[rev]
        match=[e for e in old['rows'] if e['ref']==ref]
        require(len(match)==1,'无此引用 '+ref)
        a=match[0]; now=self.current
        if old is now:return a
        require(all(old[k]==now[k] for k in ('bundle','pid','popup')),'应用、进程或弹窗变化，旧引用失效')
        require(old['view']==now['view'] or (a['name'] and a['role']=='text' and 'selected' in a['state']) or
                (old['view'].startswith('已选择') and now['view'].startswith('已选择')),'页面已变化，请改用新引用')
        candidates=[e for e in now['rows'] if key(e)==key(a) and e['active']]
        if a['role'] in ('text_field','search_field') and a['value']:
            candidates=[e for e in candidates if e['value']==a['value']]
        if not a['name'] and not a['identifier']:
            candidates=[e for e in candidates if e['id']==a['id'] and e['box']==a['box'] and e['value']==a['value']]
        if len(candidates)==1 and (candidates[0]['id']!=a['id'] or candidates[0]['box']!=a['box']):
            require(sum(key(e)==key(a) for e in old['rows'])==1,'同名控件身份变化，请刷新')
        if len(candidates)>1:
            candidates=[e for e in candidates if e['id']==a['id'] and e['box']==a['box']]
        require(len(candidates)==1,'引用失效或无法唯一重定位 '+ref)
        return candidates[0]


    def image(self):
        with tempfile.TemporaryDirectory(dir=b.WORK) as tmp:
            path=Path(tmp)/'frame.png'
            t=clock(); result=b.call('screenshot','-o',str(path))
            capture=ms(t)
            with Image.open(path) as im: img=im.convert('RGB')
            return img,{'capture_ms':capture,'iph_ms':result.get('elapsed_ms'),'decode_ms':ms(t)-capture}
    def encode(self,img,timing,size=960,quality=66,crop=None):
        t=clock()
        require(size in (640,960,1280,1590,2384,3180) and 30<=quality<=95,'分辨率或质量越界')
        token=secrets.token_hex(8)
        self.frames[token]=(clock(),img.size,img.resize((318,238),Image.Resampling.BILINEAR))
        if len(self.frames)>12:self.frames.popitem(last=False)
        w,h=img.size
        if crop:
            x,y,r,bottom=map(float,crop)
            require(0<=x<r<=w/2 and 0<=y<bottom<=h/2,'裁剪框越界，请用逻辑点 x1,y1,x2,y2')
            img=img.crop(tuple(round(2*k) for k in [x,y,r,bottom]))
        img.thumbnail((size,size),Image.Resampling.BILINEAR)
        buf=io.BytesIO();img.save(buf,'JPEG',quality=quality)
        jpeg=base64.b64encode(buf.getvalue()).decode()
        return dict(frame=token,jpeg=jpeg,width=w,height=h,crop=crop or [0,0,w/2,h/2],image_size=img.size,
                    timing={**timing,'encode_ms':ms(t),'bytes':len(buf.getvalue())})
    def capture(self,**opts):return self.encode(*self.image(),**opts)
    def check_frame(self,token,xy):
        require(token in self.frames,'没有可用的画面基准，请重新截图')
        when,size,old=self.frames[token]
        require(size==(3180,2384),'方向或分辨率未校准')
        img,timing=self.image()
        changed=img.size!=size
        if not changed:
            new=img.resize(old.size,Image.Resampling.BILINEAR)
            delta=ImageChops.difference(old,new).convert('L')
            mask=delta.point(lambda n:255 if n>26 else 0)
            changed=ImageStat.Stat(mask.crop((0,6,318,238))).mean[0]>1.6
            for x,y in zip(xy[::2],xy[1::2]):
                px=x/5;py=y/5
                patch=mask.crop((int(px-13),int(py-7),int(px+13),int(py+7)))
                changed|=ImageStat.Stat(patch).mean[0]>3
        if changed:
            raise Moved(self.encode(img,timing))
    def locate(self,q,rev,session):
        rows=self.current['rows']
        if 'ref' in q:rows=[self.byref(q['ref'],rev,session)]
        parent=self.byref(q['parent'],rev,session)['ref'] if 'parent' in q else None
        matches=[]
        pattern=re.compile(q['regex']) if 'regex' in q else None
        for e in rows:
            if e['hidden'] and not (e['hidden']=='system' and q.get('system')):continue
            if parent and e['parent']!=parent:continue
            if 'name' in q and e['name']!=q['name']:continue
            if 'role' in q and e['role']!=q['role']:continue
            if 'value' in q and e['value']!=q['value']:continue
            if 'state' in q and q['state'] not in e['state'].split():continue
            if 'region' in q:
                region=q['region']
                x,y=point(e)
                if isinstance(region,list):
                    l,t,r,bottom=region
                    if not(l<=x<r and t<=y<bottom):continue
                elif region not in (e['area'], 'left' if e['area']=='左侧' else 'main'):continue
            text=ui_text(e)
            if 'contains' in q and q['contains'] not in text:continue
            if 'text' in q and q['text'] not in text:continue
            if pattern and not pattern.search(text,timeout=.015):continue
            matches.append(e)
        return matches
    def ax(self,e,scroll=None,guard=lambda:None):
        require(e['active'],'不可操作或已离屏')
        arg=selector(e)
        args=['scroll',scroll,'--ax-at',arg] if scroll else ['tap',arg,'--ax','--no-wait']
        try:return b.call(*args)
        except ValueError as err:
            # Only a definite failure to locate before dispatch allows re-resolution.
            if 'no element matches' not in str(err):raise
            old=self.current
            self.observe()
            again=self.byref(e['ref'],old['rev'],old['session'])
            require(again['id']!=e['id'],'控件不可定位，请重新读取')
            args[3 if scroll else 1]=selector(again)
            guard()
            return b.call(*args)
class Moved(ValueError):
    def __init__(self,frame):
        self.frame=frame
        super().__init__('画面已变，已停止。请按新画面重新定位')


QUERY=set('ref name role value contains regex parent region text state system'.split())
KEYS={'esc','return','backspace','tab','cmd+a','space','up','down','left','right'}
FIELDS={}
for names,fields in [
 ('tap double_tap long_press','target points unit'),('drag swipe','points unit'),
 ('select','target'),('scroll scroll_until collect','target direction max_scrolls anchor restore'),
 ('wait_for wait_gone assert find','target timeout_ms retries'),('type replace','text'),('key','key'),
 ('home clear',''),('open_app','bundle'),('screenshot','size quality crop'),('snapshot','full')]:
    for a in names.split():FIELDS[a]=set(fields.split())
def numbers(x,n):
    return isinstance(x,list) and len(x)==n and all(type(i) in (int,float) and math.isfinite(i) for i in x)
def query(q):
    require(isinstance(q,dict) and q and not set(q)-QUERY,'定位字段不正确')
    for k,v in q.items():
        if k=='region':require(v in ('left','main','主区','左侧') or numbers(v,4),'region 无效')
        elif k=='system':require(type(v)==bool,'system 要求布尔值')
        else:require(isinstance(v,str) and 0<len(v)<=1500 and '\0' not in v,'定位字段无效 '+k)
        if k=='regex':
            require(len(v)<=180,'正则过长')
            re.compile(v)
        if k in ('ref','parent'):require(re.fullmatch('e[1-9][0-9]*',v),'引用格式 e数字')
    return q
def target(s):
    v=s.get('target')
    if isinstance(v,dict):return query(v)
    if v is not None:
        require(isinstance(v,str) and bool(v),'目标无效')
        if v=='$result':return v
        return query({'ref' if re.fullmatch('e[1-9][0-9]*',v) else 'name':v})
    return query({k:s[k] for k in QUERY if k in s})
def coords(s):
    xy=s.get('points');n=4 if s['action'] in ('swipe','drag') else 2
    require(numbers(xy,n),'坐标格式错误')
    u=s.get('unit','pt');require(u in ('pt','px','%'),'unit 应为 pt、px 或 %')
    out=[]
    for v,m in zip(xy,[1590,1192]*2):
        x=v/2 if u=='px' else v*m/100 if u=='%' else v
        require(0<=x<m,'坐标越界')
        out.append(x)
    return out
def validate(s):
    a=s.get('action');require(a in FIELDS,'未知操作 '+str(a))
    valid=FIELDS[a]|{'action','skip_if','if_present'}
    if 'target' in valid:valid|=QUERY
    require(not set(s)-valid,'非法字段 '+str(set(s)-valid))
    for k in ('skip_if','if_present','anchor'):
        if k in s:query(s[k])
    for k in ('restore','full'):
        if k in s:require(type(s[k])==bool,'需要布尔值')
    if 'points' in s or a in ('swipe','drag'):
        coords(s);require(not set(s)&(QUERY|{'target'}),'坐标和控件互斥')
    elif 'target' in valid:
        require(not ('target' in s and set(s)&QUERY),'请使用一种定位写法')
        target(s)
    if a in ('type','replace'):require(isinstance(s.get('text'),str) and 0<len(s['text'])<=1500 and '\0' not in s['text'],'文本无效')
    if a=='key':require(s.get('key') in KEYS,'不支持该按键')
    if a=='open_app':require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{1,159}',s.get('bundle','')),'bundle 无效')
    require(s.get('direction','down') in ('down','up'),'方向无效')
    for k,lo,hi in [('retries',0,4),('max_scrolls',1,12),('timeout_ms',100,60000),('quality',30,95)]:
        if k in s:require(type(s[k])==int and lo<=s[k]<=hi,k+' 越界')
    if 'size' in s:require(s['size'] in (640,960,1280,1590,2384,3180),'截图尺寸无效')
    if 'crop' in s:
        require(numbers(s['crop'],4),'crop 格式错误')
        l,t,r,bottom=s['crop'];require(0<=l<r<=1590 and 0<=t<bottom<=1192,'crop 越界')
def compile_plan(doc):
    require(isinstance(doc,dict) and not set(doc)-{'steps','for_each','return','app','max_seconds'},'计划字段错误')
    items=doc.get('for_each',[''])
    require(isinstance(items,list) and 1<=len(items)<=50 and all(isinstance(x,str) and len(x)<=300 for x in items),'for_each 限 1–50 个字符串')
    require(doc.get('return','compact') in ('compact','full') and isinstance(doc.get('app',''),str),'return 或 app 无效')
    require(type(doc.get('max_seconds',900))==int and 1<=doc.get('max_seconds',900)<=1800,'时间上限 1–1800 秒')
    output=[]
    def add(rows,item,i,guards,depth):
        require(isinstance(rows,list) and 0<len(rows)<=150 and depth<5,'steps 需非空，最多四层')
        def sub(x):
            if isinstance(x,str):return x.replace('$'+'{item}',item)
            if isinstance(x,dict):return {k:sub(v) for k,v in x.items()}
            if isinstance(x,list):return [sub(v) for v in x]
            return x
        for row in rows:
            require(isinstance(row,dict),'步骤必须是对象')
            require(len(output)<300,'最多 300 步')
            if 'if' in row:
                require(not set(row)-{'if','then','else'},'分支字段错误')
                idx=len(output)
                output.append((i,guards,{'action':'branch','condition':query(sub(row['if']))}))
                add(row.get('then'),item,i,guards+[(idx,True)],depth+1)
                if 'else' in row:add(row['else'],item,i,guards+[(idx,False)],depth+1)
            else:
                s=sub(row);validate(s)
                output.append((i,guards,s))
    for i,item in enumerate(items):add(doc.get('steps'),item,i,[],0)
    return output


class Cancelled(Exception):pass

class Job:
    def __init__(self,device,request):
        self.d=device
        self.doc=request['plan']
        self.plan=compile_plan(self.doc)
        self.rev=request.get('rev')
        self.session=request.get('session')
        self.start=request.get('start',1)
        require(type(self.start)==int and 1<=self.start<=len(self.plan),'起始步骤越界')
        self.frame=request.get('frame')
        self.token=secrets.token_hex(8)
        self.stop=threading.Event();self.resume=threading.Event();self.resume.set()
        self.last=None;self.answers={};self.log=[];self.files=[];self.collected=[]
        self.status='running';self.error='';self.index=0;self.initial_ms=0;self.uncertain=False
        self.began=clock();self.ended=None
    def checkpoint(self):
        if self.stop.is_set():raise Cancelled
        if not self.resume.is_set():
            self.status='paused'
            while not self.resume.wait(.15):
                if self.stop.is_set():raise Cancelled
            if self.stop.is_set():raise Cancelled
            self.status='running'
            self.d.observe()
            if self.stop.is_set():raise Cancelled
        require(clock()-self.began<=self.doc.get('max_seconds',900),'任务超过总时间限制')
        if self.doc.get('app'):require(self.d.current['bundle']==self.doc['app'],'前台应用不符，已停止')
    def summary(self):
        log=self.log[:]
        counts=collections.Counter(x['status'] for x in log)
        view=(self.final if self.ended else self.d.current) or {}
        return dict(initial_ms=self.initial_ms,verify_screen=self.uncertain,job=self.token,status=self.status,completed=counts['done'],skipped=counts['skip'],failed=counts['failed'],
                    elapsed_ms=round(((self.ended or clock())-self.began)*1000),last_step=self.index,total=len(self.plan),
                    action=self.plan[self.index-1][2]['action'] if self.index else '',error=self.error,
                    current_screen=' · '.join(x for x in [view.get('app'),view.get('view'),view.get('popup')] if x),
                    rev=view.get('rev'),captures=len(self.files),found=len(self.collected))
    def locate(self,q):
        if q=='$result':
            require(self.last,'缺少本轮 find 结果')
            return [self.d.byref(*self.last)]
        return self.d.locate(q,self.rev,self.session)
    def one(self,q):
        matches=self.locate(q)
        require(len(matches)==1,'匹配 '+str(len(matches))+' 个控件，请指定区域或引用 '+', '.join(e['ref'] for e in matches[:8]))
        return matches[0]
    def wait(self,s):
        act=s['action'];q=target(s)
        deadline=clock()+s.get('timeout_ms',8000)/1000
        retries=s.get('retries',30 if act.startswith('wait') else 0)
        for attempt in range(retries+1):
            self.checkpoint()
            found=self.locate(q)
            if (not found if act=='wait_gone' else found):
                if act=='find':
                    e=self.one(q)
                    self.last=(e['ref'],self.d.rev,self.d.generation)
                    return dict(ref=e['ref'],name=e['name'])
                return {'matches':len(found)}
            if clock()>=deadline or attempt==retries:break
            self.d.observe()
        raise ValueError('条件未满足 '+str(q)[:120])
    def remember(self,f):
        self.files.append(f);self.frame=f['frame']
        if len(self.files)>5:self.files.pop(0)
    def after(self,r):
        if self.stop.is_set():raise Cancelled
        if r.get('note') or r.get('outcome')=='unknown' or (r.get('warning') or {}).get('code') in ('tap_unreadable','input_unconfirmed','ax_action_unconfirmed'):
            self.frame=None
            # Only a separate, explicit postcondition can confirm a missing native acknowledgement.
            following=self.plan[self.index] if self.index<len(self.plan) else None
            condition=None
            if following and not following[1] and following[0]==self.plan[self.index-1][0]:
                step=following[2]
                if step['action'] in ('assert','wait_for') and not {'skip_if','if_present'} & step.keys():
                    q=target(step)
                    if isinstance(q,dict) and 'name' in q and self.d.current and not self.locate(q):condition=q
            try:
                self.d.observe()
                if condition and len(self.locate(condition))==1:
                    return dict(verified_by=condition,ack='unknown',device_ms=r.get('elapsed_ms'),view=self.d.current['view'])
            except Exception:pass
            raise ValueError('操作结果未知，已尝试重新读取，请核对现场')
        t=clock()
        v=self.d.observe(cached=True)
        self.frame=None
        return dict(recheck_ms=ms(t),device_ms=r.get('elapsed_ms'),changed=r.get('screen_changed'),
                    view=v['view'],warning=(r.get('warning') or {}).get('code'))
    def scroll(self,s):
        direction=s.get('direction','down');a=s['action'];q=target(s)
        seen=set();pages=set();n=0;start=None
        def page():
            return tuple((e['role'],e['name'],e['value'],round(e['box'][1])) for e in self.d.current['rows'] if not e['hidden'])
        def move(direction):
            self.checkpoint()
            if 'anchor' in s or a=='scroll':
                anchor=self.one(s.get('anchor',q))
            else:
                vis=[e for e in self.d.current['rows'] if e['active'] and not e['hidden'] and e['area']=='主区' and e['box'][1]>85]
                require(vis,'没有滚动锚点，请指定 anchor')
                anchor=min(vis,key=lambda e:abs(point(e)[1]-self.d.current['height']/2))
            return self.after(self.d.ax(anchor,direction,self.checkpoint))
        if a=='scroll':return move(direction)
        start=page()
        while True:
            self.checkpoint()
            found=self.locate(q)
            if a=='scroll_until' and found:return {'scrolls':n,'matches':len(found)}
            for e in found:
                k=(e['role'],e['name'],e['value'],e['identifier'],e['parentName'])
                if k not in seen:
                    seen.add(k)
                    self.collected.append([e['role'],e['name'],e['value']])
            p=page()
            if n>=s.get('max_scrolls',5) or p in pages:break
            pages.add(p);move(direction)
            if page()==p:break
            n+=1
        if a=='scroll_until':raise ValueError('达到滚动上限或列表末尾，目标未找到')
        if s.get('restore'):
            for _ in range(n):
                if page()==start:break
                move('up' if direction=='down' else 'down')
        return {'scrolls':n,'unique':len(seen),'at_start':page()==start}
    def execute(self,s):
        a=s['action']
        if a in ('find','wait_for','wait_gone','assert'):return self.wait(s)
        if a=='snapshot':
            v=self.d.observe(s.get('full',False))
            return {'rev':v['rev'],'count':len(v['rows'])}
        if a=='screenshot':
            f=self.d.capture(**{k:s[k] for k in ('quality','crop','size') if k in s})
            self.remember(f);return f['timing']
        if a in ('scroll','scroll_until','collect'):return self.scroll(s)
        if a in ('tap','select','long_press','double_tap','drag','swipe'):
            if 'points' in s:
                xy=coords(s);self.d.check_frame(self.frame,xy)
            else:
                el=self.one(target(s))
                require(el['active'],'控件禁用或不可操作')
                if a=='select' and 'selected' in el['state']:return {'skip':'已选中'}
                
                if a in ('tap','select'):
                    res=self.after(self.d.ax(el,guard=self.checkpoint))
                    if res.get('warning') in ('tap_unreadable','input_unconfirmed','ax_action_unconfirmed'):
                        raise ValueError('结果不确定，请核对现场')
                    res.update(ref=el['ref'],native=el['id'],name=el['name'][:90])
                    if a=='select':
                        check=[e for e in self.d.current['rows'] if key(e)==key(el) and 'selected' in e['state']]
                        require(len(check)==1,'未确认选中，请核对')
                    return res
                xy=list(point(el))
                require(self.d.current['width']==1590 and self.d.current['height']==1192,'手势方向未校准')
            self.checkpoint()
            cmd={'tap':'point','swipe':'flick'}.get(a,a)
            return self.after(b.call(cmd,*map(str,xy)))
        if a in ('type','clear','replace'):
            focused=[x for x in self.d.current['rows'] if 'focused' in x['state'] and x['active']]
            require(len(focused)==1 and focused[0]['role'] in ('text_field','search_field','text_view','text_area','editable_text'),'未找到唯一聚焦输入框')
            if a=='clear':
                if not focused[0]['value']:return {'skip':'已为空'}
                self.after(b.call('key','cmd+a'))
                self.checkpoint()
                require(any(x['id']==focused[0]['id'] and 'focused' in x['state'] for x in self.d.current['rows']),'焦点变化')
                r=b.call('key','backspace')
            else:
                if a=='replace' and focused[0]['value']==s['text']:return {'skip':'已有相同内容'}
                r=b.call('type',*(['--clear'] if a=='replace' else []),'--',s['text'])
            out=self.after(r)
            require(r.get('value_changed') is not False,'输入未确认，避免重复')
            return out
        if a=='key':return self.after(b.call('key',s['key']))
        if a=='home':return self.after(b.call('button','home'))
        if a=='open_app':
            out=self.after(b.call('launch',s['bundle']))
            require(self.d.current.get('bundle')==s['bundle'],'未确认应用在前台')
            return out
        raise ValueError('非法步骤')
    def run(self):
        t=clock()
        try:
            with b.exclusive():
                first=self.plan[self.start-1][2]
                # iph performs its own fresh native lookup, including all id and label guards.
                can_use=(self.d.current and self.rev==self.d.rev and self.session==self.d.generation
                         and clock()-self.d.observed_at<10 and first['action']=='tap'
                         and 'ref' in first and 'skip_if' not in first and 'if_present' not in first and not self.doc.get('app'))
                visual_only=not self.doc.get('app') and all(('points' in step or step['action']=='screenshot') and not ('skip_if' in step or 'if_present' in step) for _,_,step in self.plan)
                if not can_use and not visual_only and not (first['action']=='snapshot' and not self.doc.get('app') and set(first)<= {'action','full'}):self.d.observe()
                self.initial_ms=ms(t)
                iteration=-1
                for i,(it,guards,s) in enumerate(self.plan):
                    if i+1<self.start:continue
                    if iteration!=it:self.last=None;iteration=it
                    self.index=i+1;t=clock()
                    self.checkpoint()
                    entry=dict(step=i+1,iteration=it+1,action=s['action'])
                    if any(n in self.answers and self.answers[n]!=want for n,want in guards):out={'skip':'条件分支'}
                    elif any(n not in self.answers for n,want in guards):raise ValueError('请从 if 步骤开始')
                    elif s['action']=='branch':
                        self.answers[i]=bool(self.locate(s['condition']))
                        out={'branch':self.answers[i]}
                    elif 'skip_if' in s and self.locate(s['skip_if']):out={'skip':'状态已满足'}
                    elif 'if_present' in s and not self.locate(s['if_present']):out={'skip':'条件不符'}
                    else:out=self.execute(s)
                    if out.get('warning') and i+1<len(self.plan) and self.plan[i+1][2]['action'] not in ('wait_for','wait_gone','assert','snapshot','screenshot'):
                        raise ValueError('设备未确认操作：'+str(out['warning'])+'，请核对现场')
                    self.log.append(dict(entry,ms=ms(t),status='skip' if 'skip' in out else 'done',**out))
                    if self.stop.is_set():raise Cancelled
            self.status='done'
        except Cancelled:self.status='stopped';self.uncertain=True
        except Exception as err:
            if isinstance(err,Moved):self.remember(err.frame)
            self.uncertain=True
            if isinstance(err,b.DeviceTimeout):
                self.error='结果不明，未自动重发'
                self.frame=None
            self.error=(self.error+' '+str(err)).strip()[:260]
            self.log.append(dict(step=self.index,action=self.plan[max(self.index-1,0)][2]['action'],ms=ms(t),status='failed',error=self.error))
            self.status='partial' if self.index>1 else 'failed'
        finally:
            self.final=self.d.current; self.ended=clock()



