"""USB-only preflight for the paired test iPad. Includes landscapeLeft gesture correction."""
import json,os,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parent.parent/'work'
exe=root/'iph'/'iph.exe'
os.environ.update(IPH_STATE_DIR=str(root/'state'),IPH_CONFIG_DIR=str(root/'config'))
target=(root/'target.txt').read_text(encoding='utf-8-sig').strip()
args=sys.argv[1:]
if not args: args=['doctor','--no-touch-test']
if any(a.startswith('--udid') for a in args) or args[0] in ('connect','setup') or '--fix-wifi' in args:
    sys.exit('Use the paired USB target only.')
if args[0] not in ('devices','stop','--help','--version'):
    data=json.loads(subprocess.check_output([exe,'devices']))
    if not any(d['udid']==target and d['connection']=='usb' and d['paired'] for d in data['devices']):
        sys.exit('Paired iPad unavailable over USB.')
pmd=[root/'v'/'Scripts'/'python.exe','-m','pymobiledevice3']
if args[0]=='start':
    subprocess.run([exe,'--udid',target,'stop'],check=False,stdout=sys.stderr)
    subprocess.run([*pmd,'mounter','auto-mount','--udid',target],check=True)
    args=['doctor','--no-touch-test']
if args[0] in ('point','drag','flick','double_tap','long_press'):
    if len(args)!=(5 if args[0] in ('drag','flick') else 3):
        sys.exit('point X Y | drag X1 Y1 X2 Y2 (logical points)')
    info=json.loads(subprocess.check_output([*pmd,'developer','core-device','get-display-info','--udid',target]))
    panel=next(d for d in info['displays'] if d.get('primary'))
    if (info['orientation']['currentDeviceOrientation']!='landscapeLeft' or
        panel['bounds'][1]!=[3180,2384] or panel['pointScale']!=2 or
        panel['currentOrientation']!='rot0' or panel['nativeOrientation']!='rot270'):
        sys.exit('Unverified rotation or resolution. Use AX selectors.')
    coords=[]
    for x,y in zip(map(float,args[1::2]),map(float,args[2::2])):
        if not (0<=x<1590 and 0<=y<1192): sys.exit('Outside display')
        coords.extend([round(1590*(1-y/1192),2),round(1192*x/1590,2)])
    cmd=args[0]
    args=['tap' if len(coords)==2 else 'swipe',','.join(map(str,coords))]+{'double_tap':['--double'],'long_press':['--long','800'],'drag':['--drag','--duration','700'],'flick':['--duration','360']}.get(cmd,[])
    if len(coords)==2: args.append('--no-wait')
sys.exit(subprocess.call([exe,'--udid',target,*args]))


