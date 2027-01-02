import subprocess as S,re,time,os,hashlib,xml.etree.ElementTree as X
PK='org.pelodrive.app'; n=[0]; L=open('out/check.log','w')
def log(*a):
    m=' '.join(map(str,a)); print(m,flush=True); L.write(m+'\n'); L.flush()
def adb(*a,**k): 
    r=S.run(['adb',*a],capture_output=True,text=not k.get('raw'),timeout=k.get('t',180)); return r.stdout if k.get('raw') else r.stdout+r.stderr
def sh(c,**k): return adb('shell',c,**k)
def nodes():
    for _ in range(4):
        sh('uiautomator dump /data/local/tmp/u.xml'); t=sh('cat /data/local/tmp/u.xml')
        if '<hierarchy' in t:
            try: return [(e.get('text') or e.get('content-desc') or '',list(map(int,re.findall(r'\d+',e.get('bounds'))))) for e in X.fromstring(t[t.index('<?xml'):]).iter('node')]
            except Exception as e: log('dump',e)
        time.sleep(2)
    return []
def texts(): return [t for t,_ in nodes() if t.strip()]
def shot(name):
    n[0]+=1; f=f'out/{n[0]:02d}-{name}.png'; open(f,'wb').write(adb('exec-out','screencap','-p',raw=True)); log('  shot',f); log('  text:',' | '.join(x.replace('\n',' / ')[:160] for x in texts())[:1800])
def find(p): return next(((t,b) for t,b in nodes() if re.search(p,t,re.I|re.S)),None)
def wait(p,s=60):
    e=time.time()+s
    while time.time()<e:
        f=find(p)
        if f: return f
        time.sleep(1)
def tap(p,s=30,scroll=True):
    f=wait(p,s)
    for _ in range(4):
        if f or not scroll: break
        sh('input swipe 640 650 640 250 300'); f=wait(p,4)
    if not f: shot('missing'); raise SystemExit('cannot find '+p)
    b=f[1]; sh(f'input tap {(b[0]+b[2])//2} {(b[1]+b[3])//2}'); log('tap',f[0][:60]); time.sleep(2)
def start():
    sh(f'am force-stop {PK}'); sh(f'am start -n {PK}/.runtime.UsbLibrary'); time.sleep(4)
def drive():
    start(); tap(r'PeloDrive\.img|test image|Open drive'); 
    if not wait(r'USB library',60): shot('nolib'); raise SystemExit('library not open')
def close():
    tap(r'^PeloDrive menu|^P$'); shot('menu'); tap(r'Close app'); 
def step(name,f):
    log('\n==',name)
    try: f(); log('RESULT',name,'ok')
    except (SystemExit,Exception) as e: log('RESULT',name,'FAILED',repr(e)); 
log('android',sh('getprop ro.build.version.release; getprop ro.product.cpu.abilist; uname -r').split())
log(adb('root')); time.sleep(4); adb('wait-for-device')
sh('wm size 1280x800; wm density 160; settings put global window_animation_scale 0; settings put global transition_animation_scale 0')
vol=''
for _ in range(20):
    v=sh('sm list-volumes all'); m=re.search(r'public:\S+ mounted (\S+)',v)
    if m: vol=m.group(1); break
    time.sleep(3)
log('volumes',v.split('\n'),'->',vol)
log(adb('install','-r','pd/usb/build/outputs/apk/debug/usb-debug.apk')); start(); shot('first-open')
DST=f'/storage/{vol}/Android/data/{PK}/files/PeloDrive.img'
def push(src):
    sh(f'am force-stop {PK}'); sh(f'mkdir -p {os.path.dirname(DST)}'); log(adb('push',src,DST)[-200:])
def s1(): push('pd/.local/direct-probe/PeloDrive.img'); start(); shot('drives'); drive(); shot('library')
step('open drive',s1)
def s2(): tap(r'^Open$|Direct Probe'); f=wait(r'PASS|FAIL',90); shot('temporary'); assert f and 'PASS' in f[0],f; close(); time.sleep(4); shot('closed')
def launch(k,stop):
    if stop or k==0: drive()
    sh('logcat -c'); f=find(r'^Open$'); b=f[1]; t=time.time(); sh(f'input tap {(b[0]+b[2])//2} {(b[1]+b[3])//2}'); r='';dumped=False
    while time.time()-t<110:
        time.sleep(1); m=re.search(r'Direct Probe · (PASS|FAIL \(\d+\))',sh('logcat -d -s DirectProbe:V'))
        if m: r=m.group(1); break
        if time.time()-t>12 and not dumped:
            dumped=True; o=''
            for p in sh('pgrep -f org.pelodrive.app').split()+sh('pidof vold').split():
                o+=f'\n##### {p} '+sh(f'cat /proc/{p}/cmdline')+'\n'+sh(f'debuggerd -b {p}',t=60)
            o+='\n##### system\n'+sh('debuggerd -j $(pidof system_server)',t=60)+'\n## mounts\n'+sh('cat /proc/mounts | grep -i fuse')
            open(f'out/stall-{k}-{stop}.txt','w').write(o)
    log('launch',k,'after force stop' if stop else 'same PeloDrive','->',r or 'none','%.1fs'%(time.time()-t)); open(f'out/full-{k}-{stop}.txt','w').write(sh('logcat -d -v threadtime'))
    close(); time.sleep(5)
for k in range(4): step(f'n{k}',lambda:launch(k,False))
for k in range(4,7): step(f's{k}',lambda:launch(k,True))
