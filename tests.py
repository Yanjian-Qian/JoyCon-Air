import remote as m
import time, tempfile, struct, asyncio
from pathlib import Path
from types import SimpleNamespace as Obj
def simulate(s,root):
    out=[]
    r=s=='R'
    rem=m.Remote(s,lambda *a:out.append(a),root)
    m.view.remote=rem
    h=16 if r else 32
    p=2 if r else 1
    t=1.
    def seq(n,b=0,middle=0,rate=(0,0,0),x=2048,y=2048):
        nonlocal t
        d=bytearray(64)
        d[4 if r else 6]=b;d[5]=middle
        k=13 if r else 10
        d[k:k+3]=bytes((x&255,(x>>8)|((y&15)<<4),y>>4))
        struct.pack_into('<6h',d,48,0,0,4096,*[int(v/.0075)+15 for v in rate])
        for _ in range(n):
            t+=.01;rem.receive(d,t);rem.tick(t)
    seq(10,128)
    assert not out
    seq(95,middle=h);seq(150)
    assert rem.air.stage=='right'
    seq(38,rate=(0,0,-40));seq(50)
    assert rem.air.stage=='up'
    seq(38,rate=(40,0,0));seq(100)
    assert not out and rem.air.stage=='go'
    seq(20,rate=(0,0,-30));assert out[-1][1]>0
    seq(5);seq(20,rate=(30,0,0));assert out[-1][2]<0
    count=len(out);seq(500,rate=(.2,.2,.2));assert len(out)==count
    seq(14,middle=h);seq(50,rate=(0,0,-40));assert len(out)==count
    assert not rem.air.enabled
    for i in range(8):seq(5,1<<i);seq(2)
    seq(8,middle=p);seq(2)
    assert [i[0] for i in out[count:]]==(['down','esc','up','play'] if r else ['down','up','play','esc'])+['forward','back','right','left','full']
    seq(5,x=3150);assert out[-1][1]>0
    seq(5,middle=4 if r else 8,y=3100);assert out[-1]==('scroll',0,1)
    seq(6,middle=p,b=16);seq(4);assert rem.air.speed==2
    obj=m.Remote(s,store=root)
    assert obj.air.axes and obj.air.speed==2
    seq(135,middle=p);seq(145)
    assert rem.air.stage=='right'
    seq(100,middle=h);seq(5)
    assert not rem.active
    n=len(out);seq(50,b=128,x=3100);assert len(out)==n
    m.handle(rem,'on');seq(3);assert rem.active
    print(s,'OK')
with tempfile.TemporaryDirectory(dir='.') as tmp:
    for s in 'RL': simulate(s,Path(tmp))
assert m.imu(b'0'*8) is None
assert m.imu(bytes(64)) is None
for pid,s in [(0x66,'R'),(0x67,'L'),(0x69,None)]:
    assert m.side(Obj(manufacturer_data={1363:bytes([1,0,3,126,5,pid,32])}))==s
assert m.side(Obj(manufacturer_data={6:b'Xbox'})) is None
async def check():
    packets=[]
    async def write(c,d,response):
        packets.append(d)
    fake=Obj(services=Obj(get_characteristic=lambda _:Obj(properties=['write'])),write_gatt_char=write)
    await m.sensors(fake,m.view.remote)
    assert [p[3] for p in packets]==[2,4,7]
asyncio.run(check())
print('All OK')
