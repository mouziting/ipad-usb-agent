import json,secrets,threading,collections,time
from engine import Surface,Job,compile_plan,require,b

device=Surface()
mutex=threading.Lock()
jobs=collections.OrderedDict()
tokens=collections.OrderedDict()
current=None
def busy():return current and not current.ended
def state(j,detail=False):
    data={'summary':j.summary()}
    if j.ended:
        data.update(screen=j.final,results=j.collected,log=j.log)
        if j.files:data['image']=j.files[-1]
    elif detail:data['log']=j.log[:]
    return data

def dispatch(r):
    global current,device
    op=r['op']
    if op=='validate':
        plan=compile_plan(r['plan'])
        return {'steps':len(plan),'order':[s['action'] for _,_,s in plan]}
    with mutex:
        if op=='current':return {'summary':current.summary() if current else None}
        if op in ('pause','resume','stop','poll','file'):
            j=jobs.get(r.get('job'))
            require(j,'批次不存在或服务已重启')
            if op=='file':return j.files[int(r['index'])]
            if op=='pause':j.resume.clear()
            if op=='resume':j.resume.set()
            if op=='stop':j.stop.set();j.resume.set()
            return state(j,r.get('detail',False))
        if op=='submit' and r.get('request') in tokens:
            j=jobs.get(tokens[r['request']])
            require(j,'该请求已执行，请勿重复提交')
            return state(j)
        require(not busy(),'已有批次在运行，暂停后可继续或停止')
        if op=='submit':
            key=r.get('request')
            require(isinstance(key,str) and 12<=len(key)<=80,'提交编号无效')
            j=Job(device,r)
            jobs[j.token]=j;tokens[key]=j.token
            if len(jobs)>8:jobs.popitem(last=False)
            if len(tokens)>512:tokens.popitem(last=False)
            current=j
            def run():
                j.run()
            threading.Thread(target=run,daemon=True).start()
            return {'summary':j.summary()}
        if op=='detail':
            require(r['rev']==device.rev and r.get('session')==device.generation,'请刷新后查看')
            row=device.byref(r['ref'],r['rev'],r['session'])
            return {'node':device.raw[row['id']]}
        with b.exclusive():
            if op=='start':
                b.call('stop')
                device=Surface()
                try:
                    return {'screen':device.observe()}
                except ValueError:
                    b.perform('start')
                    return {'screen':device.observe()}
            if op=='tree':return {'screen':device.observe(bool(r.get('full')))}
            if op=='capture':return device.capture(**{k:r[k] for k in ('quality','size','crop') if k in r})
            if op=='status':return b.perform('status')
            raise ValueError('不支持此操作')


