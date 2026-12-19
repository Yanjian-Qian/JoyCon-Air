# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["bleak==2.1.1", "pyobjc-framework-ApplicationServices>=10.3; sys_platform == 'darwin'", "pyobjc-framework-Quartz>=10.3; sys_platform == 'darwin'"]
# ///
import asyncio, ctypes, sys, time, math, os
from bleak import BleakScanner, BleakClient
if sys.stdout: sys.stdout.reconfigure(encoding='utf-8',errors='replace',line_buffering=True)
INPUT='ab7de9be-89fe-49ad-828f-118f09df7fd2'
COMMAND='649d4ac9-8eb7-4e6c-af44-1ea54fe5f005'
WIN=sys.platform=='win32'
if WIN:
    user=ctypes.windll.user32
    def output(action,x=0,y=0):
        if action=='move':user.mouse_event(1,x,y,0,0)
        elif action=='scroll':user.mouse_event(2048,0,0,y*120,0)
        elif action in ('left','right'):
            b=2 if action=='left' else 8
            user.mouse_event(b,0,0,0,0)
            user.mouse_event(b*2,0,0,0,0)
        else:
            if any(user.GetAsyncKeyState(i)&32768 for i in (16,17,18,91,92)):return
            k={'play':32,'esc':27,'up':38,'down':40,'back':37,'forward':39,'full':70}[action]
            f=int(37<=k<=40)
            user.keybd_event(k,0,f,0)
            user.keybd_event(k,0,f|2,0)
else:
    import Quartz as Q
    def output(action,x=0,y=0):
        def post(e):Q.CGEventPost(Q.kCGHIDEventTap,e)
        if action=='scroll':
            post(Q.CGEventCreateScrollWheelEvent(None,1,1,y))
        elif action in ('move','left','right'):
            p=Q.CGEventGetLocation(Q.CGEventCreate(None))
            if action=='move':post(Q.CGEventCreateMouseEvent(None,5,(p.x+x,p.y+y),0))
            else:
                b=int(action=='right')
                for i in (1,2):post(Q.CGEventCreateMouseEvent(None,2*b+i,p,b))
        else:
            k={'play':49,'esc':53,'up':126,'down':125,'back':123,'forward':124,'full':3}[action]
            for pressed in (True,False):post(Q.CGEventCreateKeyboardEvent(None,k,pressed))

def side(ad):
    d=ad.manufacturer_data.get(0x553,b'')
    if d[:5]!=bytes.fromhex('0100037e05'):return None
    return {b'\x66\x20':'R',b'\x67\x20':'L'}.get(d[5:7])

def decode(d,s):
    if len(d)<16:return
    r=s=='R'
    i=13 if r else 10
    x=d[i]+((d[i+1]&15)<<8)
    y=(d[i+1]>>4)+(d[i+2]<<4)
    return d[4 if r else 6],d[5],x,y

import struct, json
from pathlib import Path
ZERO=(0.,0.,0.)
def dot(a,b): return sum(x*y for x,y in zip(a,b))
def size(v): return math.sqrt(dot(v,v))
def normalized(v):
    n=size(v)
    return tuple(x/n for x in v)
def minus(a,b):return tuple(x-y for x,y in zip(a,b))
def projected(v,axis):return minus(v,tuple(dot(v,axis)*p for p in axis))

def imu(d):
    if len(d)<60:return None
    sample=struct.unpack_from('<6h',d,48)
    if not any(sample) or all(v==-1 for v in sample):return None
    return tuple(g*.0075 for g in sample[3:])

class Air:
    def __init__(self,side,send,store):
        self.send=send
        self.path=store/('grip-'+side+'.json') if store else None
        self.axes=None
        self.speed=1
        if self.path:
            try:
                data=json.loads(self.path.read_text(encoding='utf8'))
                a,b=data['axes']
                if (len(a)==len(b)==3 and abs(size(a)-1)<.01 and abs(size(b)-1)<.01
                        and abs(dot(a,b))<.01 and type(data['speed']) is int and 0<=data['speed']<=2):
                    self.axes=a,b
                    self.speed=data['speed']
            except (OSError,ValueError,KeyError,TypeError,OverflowError):pass
        self.enabled=True
        self.seen=False
        self.last=None
        self.delay=0
        self.stage='zero'
        self.clear()
        self.reset_motion()
    def save(self):
        if self.path and self.axes:
            try:
                self.path.parent.mkdir(exist_ok=True,parents=True)
                self.path.write_text(json.dumps(dict(axes=self.axes,speed=self.speed)),encoding='utf8')
            except OSError:print('本次设置可用，无法保存到磁盘。')
    def change_speed(self,step):
        self.speed=max(0,min(2,self.speed+step))
        print('光标速度：'+('慢','标准','快')[self.speed])
        self.save()
    def clear(self):
        self.elapsed=0
        self.n=0
        self.sum=ZERO
        self.quiet=0
    def reset_motion(self):
        self.frac=[0.,0.]
        self.filtered=[0.,0.]
    def freeze(self,t,secs=.10):
        self.delay=t+secs
        self.reset_motion()
    def start(self,t,teach=False):
        self.enabled=True
        if teach:self.axes=None
        self.stage='zero'
        self.clear()
        self.freeze(t,.25)
        print('校准 · 按你平时的姿势握稳，静止约 1 秒。')
    def toggle(self,t):
        self.enabled=not self.enabled
        self.freeze(t,.18)
        if self.stage!='go':self.clear()
        print({'zero':'校准 · 静止约 1 秒。','right':'方向 1/2 · 向右转腕并停住。','up':'方向 2/2 · 向上抬起前端并停住。'}.get(self.stage,'体感已恢复。') if self.enabled else '体感已冻结，摇杆和按键仍可用。')
    def feed(self,v,t,blocked=False):
        if v is None:return
        self.seen=True
        dt=t-self.last if self.last is not None else 0
        self.last=t
        if dt<=0 or dt>.095 or blocked or t<self.delay or not self.enabled:
            self.reset_motion()
            if self.stage!='go':self.clear()
            return
        dt=min(dt,.04)
        if self.stage=='zero':
            if size(v)>4.5 or (self.n and size(minus(v,tuple(k/self.n for k in self.sum)))>2.6):
                self.clear()
                return
            self.elapsed+=dt
            self.n+=1
            self.sum=tuple(k+a for k,a in zip(self.sum,v))
            if self.elapsed>=.95 and self.n>=20:
                self.bias=tuple(k/self.n for k in self.sum)
                self.clear()
                if self.axes:
                    self.stage='go'
                    print('体感就绪 · 转腕移动光标，短按遥控开关键冻结。')
                else:
                    self.stage='right'
                    print('方向 1/2 · 手腕向右转约 15°，停住半秒，先不要转回来。')
            return
        vel=minus(v,self.bias)
        rate=size(vel)
        if self.stage!='go':
            if rate>3.0:
                self.sum=tuple(k+a*dt for k,a in zip(self.sum,vel))
                self.quiet=0
            else:self.quiet+=dt
            if self.quiet<.40:return
            sweep=self.sum
            self.clear()
            if size(sweep)<4:return
            if self.stage=='right':
                self.horiz=normalized(sweep)
                self.stage='up'
                print('方向 2/2 · 保持朝右，向上抬起手柄前端约 15°，再停住半秒。')
                return
            vert=projected(sweep,self.horiz)
            if size(vert)<.55*size(sweep):
                print('请单独向上抬起前端，别左右转动。')
                return
            self.axes=(self.horiz,normalized(vert))
            self.save()
            self.stage='go'
            self.freeze(t,.16)
            print('体感就绪 · 短按遥控开关键冻结，摆回舒适位置再短按恢复。')
            return
        if rate<.46:
            self.bias=tuple(b+a*dt*.4 for b,a in zip(self.bias,vel))
        vx,vy=dot(vel,self.axes[0]),-dot(vel,self.axes[1])
        length=math.hypot(vx,vy)
        if length<.8:
            self.filtered=[0.,0.]
            return
        gain=(14,24,38)[self.speed]*(.52+.48*min(1,length/32))*(1-.8/length)
        alpha=1-math.exp(-dt/.024)
        delta=[]
        for i,u in enumerate((vx,vy)):
            self.filtered[i]+=alpha*(u*gain-self.filtered[i])
            self.frac[i]+=self.filtered[i]*dt
            whole=math.trunc(self.frac[i])
            self.frac[i]-=whole
            delta.append(max(-100,min(100,whole)))
        if any(delta):self.send('move',*delta)

def profiles():
    base=Path(os.environ.get('LOCALAPPDATA',Path.home())) if WIN else Path.home()/'Library'/'Application Support'
    return base/'JoyCon2Remote'

async def sensors(client,rem):
    c=client.services.get_characteristic(COMMAND)
    if c is None:
        print('未发现体感控制通道，仍可使用摇杆。')
        return
    async def write(data):
        await client.write_gatt_char(c,data,response='write' in c.properties)
    for mask in (0x37,0x2f,0xff):
        try:
            for phase in (2,4):
                await write(bytes([12,145,1,phase,0,4,0,0,mask,0,0,0]))
                await asyncio.sleep(.50 if phase==2 else .35)
        except Exception as e:print('体感初始化未完成：',e)
        if rem.air.seen:break
    if not rem.air.seen:print('未检测到体感数据。请尝试重连，摇杆可继续使用。')
    try:await write(bytes.fromhex('09910107000800000100000000000000'))
    except Exception:pass

class Remote:
    def __init__(self,s,send=output,store=None):
        self.air=Air(s,send,store)
        self.plus=None
        self.combined=False
        self.s=s
        self.send=send
        self.active=False
        self.ready=False
        self.hold=None
        self.fired=False
        self.last=0
        self.prev=(0,0)
        self.xy=(0,0)
        self.wheel=False
        self.nextwheel=0
        self.center=None
        self.names=('down','esc','up','play') if s=='R' else ('down','up','play','esc')
    def receive(self,d,t):
        state=decode(d,self.s)
        if state is None:return
        b,m,x,y=state
        v=imu(d)
        if v is not None:self.air.seen=True
        if t-self.last>.25:
            self.hold=None
            self.plus=None
        self.last=t
        r=self.s=='R'
        toggle=m&(16 if r else 32)
        self.wheel=bool(m&(4 if r else 8))
        if not toggle:
            if self.hold is not None and not self.fired and self.active and self.ready:
                self.air.toggle(t)
            self.hold=None
            self.fired=False
        elif self.hold is None:self.hold=t
        elif t-self.hold>=0.8 and not self.fired:
            self.fired=True
            if r and b in (2,4):
                self.names=('down','esc','up','play') if b==4 else ('down','up','esc','play')
                print('已校准 X 和 B 键。')
            self.active=not self.active
            self.ready=False
            self.xy=(0,0)
            print('● 遥控已启用，松开按键并让摇杆回中。' if self.active else '○ 已暂停，长按同一个键恢复。')
        old,oldm=self.prev
        self.prev=b,m
        if not self.active or toggle:
            self.plus=None
            self.air.freeze(t)
            self.xy=(0,0)
            return
        if not self.ready:
            if b==0 and m==0 and abs(x-2048)<480 and abs(y-2048)<480:
                self.center=(x,y)
                self.ready=True
                self.air.start(t)
            return
        self.xy=x-self.center[0],self.center[1]-y
        if m&(2 if r else 1):
            if self.plus is None:
                self.plus=t
                self.combined=False
                self.speed_chord=False
            if b&~old&48:
                self.combined=True
                self.speed_chord=True
                self.air.change_speed(1 if b&16 else -1)
            if not self.combined and t-self.plus>=1.2:
                self.combined=True
                print('请松开按键，准备重新校准。')
            self.air.freeze(t)
            return
        if self.plus is not None:
            if not self.combined and t-self.plus<1.2:self.send('full')
            elif t-self.plus>=1.2 and not self.speed_chord:self.air.start(t,True)
            self.plus=None
        if b!=old:self.air.freeze(t,.11)
        self.air.feed(v,t,self.wheel or bool(b) or max(map(abs,self.xy))>=215)
        for i,action in enumerate(self.names+('forward','back','right','left')):
            if b&~old&(1<<i):self.send(action)

    def tick(self,t):
        if not self.active or not self.ready or t-self.last>.2:return
        a,b=self.xy
        if self.wheel:
            if abs(b)>390 and t>=self.nextwheel:
                self.send('scroll',0,1 if b<0 else -1)
                self.nextwheel=t+.13
            return
        def axis(v):
            if abs(v)<215:return 0
            return int(math.copysign(1+19*min(1,(abs(v)-215)/1080)**2,v))
        x,y=axis(a),axis(b)
        if x or y:self.send('move',x,y)

async def connect(dev,s):
    rem=Remote(s,store=profiles())
    async with BleakClient(dev,timeout=16) as client:
        print('正在连接体感传感器…')
        await client.start_notify(INPUT,lambda _,d:rem.receive(d,time.monotonic()))
        await sensors(client,rem)
        view.remote=rem
        print('已连接 '+('右手柄，长按 HOME' if s=='R' else '左手柄，长按截图键')+' 0.8 秒启用。')
        if not rem.air.seen:print('没有体感数据，请重新搜索手柄。')
        start=time.monotonic()
        while client.is_connected:
            now=time.monotonic()
            if now-(rem.last or start)>7:raise TimeoutError('未收到连续输入，请重新按 SYNC')
            rem.tick(now)
            await asyncio.sleep(.012)
import threading, queue, traceback

class View:
    status='正在准备蓝牙…'
    remote=None
    details=''
    commands=queue.SimpleQueue()

    stop=threading.Event()

    def post(self,cmd):
        self.commands.put(cmd)
    def rows(self):
        r=self.remote
        paired=r is not None
        live=bool(r and r.active)
        speed=r.air.speed if paired else -1
        gyro=live and r.air.enabled
        prefix=('右' if r.s=='R' else '左')+'手柄' if paired else 'Joy-Con 2'
        head=prefix+('   ·   '+('全局遥控' if live else '已暂停') if paired else '   ·   蓝牙')
        return [
          ('head',head,False),('state',self.status,False),None,
          ('on','暂停全部控制' if live else '启用全局遥控',paired),
          ('gyro','冻结体感' if gyro else '恢复体感',live and r.air.seen),
          ('learn','重新校准方向',live and r.air.seen),None,
          ('slow','慢速',paired,speed==0),('normal','标准速度',paired,speed==1),
          ('fast','快速',paired,speed==2),None,
          ('scan','断开并重新搜索' if paired else '重新搜索手柄',True),
          ('help','连接与操作说明',True),
          ('quit','退出',True)]
view=View()
def print(*msg,**kwargs):
    text=' '.join(map(str,msg))
    view.details=text
    view.status=text if len(text)<39 else text[:38]+'…'
    if sys.stdout:sys.stdout.write(text+'\n')
def handle(r,cmd):
    t=time.monotonic()
    if cmd=='on':
        r.active=not r.active
        r.ready=False
        r.xy=(0,0)
        print('松开按键并让摇杆回中。' if r.active else '全部控制已暂停。')
    elif cmd=='learn' and r.active:r.air.start(t,True)
    elif cmd=='gyro' and r.active:r.air.toggle(t)
    elif cmd in ('slow','normal','fast'):
        r.air.change_speed(('slow','normal','fast').index(cmd)-r.air.speed)
async def session(test=False):
    while not view.stop.is_set():
        found={}
        def filt(dev,ad):
            s=side(ad)
            if s:found[dev.address]=s
            return bool(s)
        print('长按手柄侧面 SYNC，直到指示灯滚动。')
        try:
            dev=await BleakScanner.find_device_by_filter(filt,timeout=3 if test else 40)
            if test:
                print('BLE scan OK, Joy-Con 2 detected:',bool(dev))
                return
            if dev:await connect(dev,found[dev.address])
        except Exception as ex:
            if test:raise
            print('检查蓝牙权限后重试 ·',str(ex))
            await asyncio.sleep(5)
        finally:
            if view.remote:
                view.remote.active=False
                view.remote=None
        await asyncio.sleep(.6)

async def supervise():
    task=asyncio.create_task(session())
    try:
        while not view.stop.is_set():
            while not view.commands.empty():
                cmd=view.commands.get()
                if cmd=='scan':
                    if view.remote:view.remote.active=False
                    task.cancel()
                    await asyncio.gather(task,return_exceptions=True)
                    task=asyncio.create_task(session())
                elif view.remote:handle(view.remote,cmd)
            if task.done():await task
            await asyncio.sleep(.04)
    finally:
        if view.remote:view.remote.active=False
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)

def worker():
    try:asyncio.run(supervise())
    except Exception as ex:print('蓝牙异常，请重启 ·',str(ex))
def start_worker():
    th=threading.Thread(target=worker,daemon=True)
    th.start()
    return th

HELP="""先打开蓝牙，长按侧面 SYNC，等手柄灯滚动。
右手柄长按 HOME 或左手柄长按截图键 0.8 秒启用。
静止一秒，然后向右转腕、停住，再向上抬起前端。
短按同一个键冻结体感，调整姿势后再按一次恢复。
长按暂停全部控制。快捷键作用于当前窗口。

摇杆微调光标，按住摇杆上下推可滚动
ZR / ZL 左击，R / L 右击
A / → 播放，B / ← 退出全屏
X / ↑ 上一条，Y / ↓ 下一条，SL / SR 快退快进
短按 + / − 发送 F，长按 1.2 秒重新校准
按住 + / − 再按 SL 降速或 SR 加速"""

def winui():
    import pystray
    from PIL import Image
    from pathlib import Path
    class AirTray(pystray.Icon):
        opened=False
        def _on_notify(self,wparam,lparam):
            if lparam not in (0x202,0x205):return super()._on_notify(wparam,lparam)
            self.opened=True
            try:return super()._on_notify(wparam,0x205)
            finally:self.opened=False
    def action(cmd):
        def run(icon,item):
            if cmd=='quit':view.stop.set();icon.stop()
            elif cmd=='help':
                threading.Thread(target=lambda:user.MessageBoxW(None,HELP+'\n\n'+view.details,'Joy-Con 2  ·  体感遥控',64),daemon=True).start()
            else:view.post(cmd)
        return run
    def menu(rows):
        M=pystray.MenuItem
        return pystray.Menu(*(M(row[1],action(row[0]),enabled=row[2],
              checked=(lambda _,v=row[3]:v) if len(row)==4 else None,radio=len(row)==4,
              default=row[0]==('on' if view.remote else 'help')) if row else pystray.Menu.SEPARATOR for row in rows))
    icons=[Image.open(Path(__file__).with_name(n+'.png')).convert('RGBA') for n in ('idle','live','hold')]
    icon=AirTray('JoyCon2Remote',icons[0],'Joy-Con 2  ·  体感遥控',menu(view.rows()))
    def setup(i):
        prev=None
        i.visible=True
        if '--smoke' in sys.argv:
            view.remote=Remote('R')
            view.remote.active=True
            view.remote.air.seen=True
            i.menu=menu(view.rows())
            print('菜单测试',len(i.menu.items))
            time.sleep(.7)
            view.stop.set()
            i.stop()
            return
        start_worker()
        try:
            while not view.stop.is_set():
                rows=view.rows()
                if prev!=rows and not i.opened:
                    i.menu=menu(rows)
                    i.title='Joy-Con 2  ·  '+view.status
                    r=view.remote
                    i.icon=icons[0 if not r or not r.active else 1 if r.air.enabled else 2]
                    if not prev or prev[1]!=rows[1]:
                        if not prev or view.status.startswith(('方向','校准','已连接','体感就绪','未检测','检查蓝牙','请单独','全部控制','体感已')):
                            i.notify(view.status,'Joy-Con 2  ·  体感遥控')
                    prev=rows
                view.stop.wait(.15)
        except Exception:
            view.stop.set()
            user.MessageBoxW(None,traceback.format_exc(),'Joy-Con 2',16)
            i.stop()
    icon.run(setup)

def macui():
    import AppKit as A
    import objc
    from Foundation import NSObject,NSTimer,NSRunLoop,NSRunLoopCommonModes
    from HIServices import AXIsProcessTrustedWithOptions,kAXTrustedCheckOptionPrompt,AXIsProcessTrusted
    app=A.NSApplication.sharedApplication()
    app.setActivationPolicy_(A.NSApplicationActivationPolicyAccessory)
    class JCMenuController(NSObject):
        def install(self):
            self.item=A.NSStatusBar.systemStatusBar().statusItemWithLength_(A.NSVariableStatusItemLength)
            self.menu=A.NSMenu.alloc().init()
            self.menu.setAutoenablesItems_(False)
            self.item.setMenu_(self.menu)
            self.items={}
            self.previous=None
            self.waiting=False
            for row in view.rows():
                if row is None:
                    self.menu.addItem_(A.NSMenuItem.separatorItem())
                    continue
                key=row[0]
                entry=A.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(row[1],'choose:','q' if key=='quit' else '')
                entry.setTarget_(self)
                entry.setRepresentedObject_(key)
                self.menu.addItem_(entry)
                self.items[key]=entry
            self.refresh_(None)
            self.timer=NSTimer.timerWithTimeInterval_target_selector_userInfo_repeats_(.15,self,'refresh:',None,True)
            NSRunLoop.mainRunLoop().addTimer_forMode_(self.timer,NSRunLoopCommonModes)
        @objc.IBAction
        def choose_(self,sender):
            key=sender.representedObject()
            if key=='quit':
                view.stop.set()
                app.terminate_(None)
            elif key=='help':
                app.activateIgnoringOtherApps_(True)
                alert=A.NSAlert.alloc().init()
                alert.setMessageText_('Joy-Con 2   ·   体感遥控')
                alert.setInformativeText_(HELP+'\n\n'+view.details)
                alert.runModal()
            else:view.post(key)
        @objc.typedSelector(b'v@:@')
        def refresh_(self,timer):
            if self.waiting and AXIsProcessTrusted():
                self.waiting=False
                start_worker()
            rows=view.rows()
            if self.previous==rows:return
            self.previous=rows
            for row in rows:
                if not row:continue
                e=self.items[row[0]]
                e.setTitle_(row[1])
                e.setEnabled_(row[2])
                if len(row)==4:e.setState_(int(row[3]))
            r=view.remote
            symbol='gamecontroller' if not r else ('pause.circle' if not r.active else 'scope' if r.air.enabled else 'hand.raised')
            btn=self.item.button()
            img=A.NSImage.imageWithSystemSymbolName_accessibilityDescription_(symbol,'Joy-Con 2')
            if img:
                img.setTemplate_(True)
                btn.setImage_(img)
                btn.setImagePosition_(A.NSImageLeft)
            status=view.status
            tip='  JC2' if not img else ''
            if status.startswith('校准'):tip='  保持静止 1 秒'
            if status.startswith('方向 1'):tip='  向右转腕，停住'
            if status.startswith(('方向 2','请单独')):tip='  向上抬，停住'
            if status.startswith('已连接'):tip='  长按 HOME' if r and r.s=='R' else '  长按截图键'
            if self.waiting:tip='  需要辅助功能权限'
            btn.setTitle_(tip)
            btn.setToolTip_(view.details)
    ctl=JCMenuController.alloc().init()
    ctl.install()
    if not AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt:True}):
        ctl.waiting=True
        print('请在辅助功能中允许 JoyCon Air。')
    else:start_worker()
    app.run()

def launch():
    if WIN:
        ctypes.windll.kernel32.CreateMutexW.restype=ctypes.c_void_p
        lock=ctypes.windll.kernel32.CreateMutexW(None,False,'JoyConTwoRemote_84f1')
        if ctypes.windll.kernel32.GetLastError()==183:
            user.MessageBoxW(None,'遥控器已经运行，请在任务栏右下角找手柄图标。如运行的是旧版，请先退出旧版。','JoyCon Air',64)
            return
        winui()
    else:
        import fcntl
        lock=open(os.path.expanduser('~/Library/Caches/JoyConTwoRemote.lock'),'a')
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return
        macui()

if __name__=='__main__':
    if '--check' in sys.argv:
        asyncio.run(session(True))
    else:launch()
