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
step('run app from drive',s2)
def saves(k):
    def go():
        drive()
        tap(r'^Details$'); shot(f'details{k}'); tap(r'^Open with USB saves$'); f=wait(r'PASS|FAIL|failed verification|could not',90); shot(f'saved-run{k}'); assert f and 'PASS' in f[0],f
        close(); g=wait(r'Saved to USB|No save changes|not',60); shot(f'after-save{k}'); log('note',g)
    return go
for k in (1,2): step(f'save {k}',saves(k))
def cut():
    sh(f'am force-stop {PK}'); adb('pull',DST,'/tmp/a.img',t=400); d=bytearray(open('/tmp/a.img','rb').read())
    M=bytes.fromhex('5044563153415645'); P=bytes.fromhex('50445631534c4f54'); at=[m.start() for m in re.finditer(re.escape(P),bytes(d)) if m.start()%4096==0 or m.start()%512==0]
    g=[(int.from_bytes(d[a+4096+28:a+4096+36],'big'),a) for a in at if d[a+4096:a+4104]==M]; log('revisions on drive',g); old=min(g)[1]
    d[old+8192:old+8192+65536]=os.urandom(65536); open('/tmp/b.img','wb').write(d); push('/tmp/b.img')
step('simulate a save cut off partway',cut)
def after(): 
    drive(); tap(r'^Details$'); tap(r'^Open with USB saves$'); f=wait(r'PASS|failed verification|stopped',90); shot('after-cut'); log('GOT',f and f[0][:200])
step('reopen with saves after the cut',after)
def plain(): drive(); tap(r'^Open$'); f=wait(r'PASS|FAIL',90); shot('plain-after-cut'); assert f and 'PASS' in f[0]
step('temporary open still works',plain)
LC='logcat -d -v time -s PeloDriveUSB:V DirectProbe:V ActivityTaskManager:I AndroidRuntime:E'
def loop():
    for poll in (0,1):
        for k in range(6):
            drive(); sh('logcat -c'); f=find(r'^Open$'); b=f[1]; t=time.time(); sh(f'input tap {(b[0]+b[2])//2} {(b[1]+b[3])//2}')
            r=''
            while time.time()-t<100:
                if poll: nodes()
                else: time.sleep(.5)
                m=re.search(r'Direct Probe · (PASS|FAIL \(\d+\))',sh('logcat -d -s DirectProbe:V'))
                if m: r=m.group(1); break
            o=sh(LC); d=re.search(r'Displayed .*UsbSlot: (\S+)',o)
            log('launch',k+1,'screen polling' if poll else 'quiet','->',r or 'no result','after %.1fs'%(time.time()-t),d and d.group(1))
            if 'FAIL' in r or not r: open(f'out/slow-{poll}-{k}.txt','w').write(o); shot('slow')
step('repeat launches',loop)
def realcut():
    push('pd/.local/direct-probe/PeloDrive.img')
    for k in (1,2): saves(f'-r{k}')()
    drive(); tap(r'^Details$'); tap(r'^Open with USB saves$'); wait(r'PASS|FAIL',90); tap(r'^PeloDrive menu|^P$')
    f=find(r'Close app'); b=f[1]; S.run(['adb','shell',f'input tap {(b[0]+b[2])//2} {(b[1]+b[3])//2}; sleep 0.25; am force-stop {PK}']); log('killed right after Close')
    drive(); tap(r'^Details$'); tap(r'^Open with USB saves$'); f=wait(r'PASS|FAIL|failed verification|stopped',90); shot('killed-mid-save'); log('GOT',f and f[0][:200])
step('kill PeloDrive during a save',realcut)
open('out/logcat.txt','w').write(sh(LC))
