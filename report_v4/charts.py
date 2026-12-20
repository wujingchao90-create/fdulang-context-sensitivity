"""Plot direct vector graphics from the archived records with fonts bundled in ReportLab."""
from pathlib import Path
import sys, csv, statistics
from reportlab import __file__ as rl
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

here=Path(__file__).resolve().parent
root=here.parent
dest=Path(sys.argv[1]) if len(sys.argv)>1 else root/'tmp'/'rebuilt'
dest.mkdir(exist_ok=True,parents=True)
def read(fn):
    with (root/'results'/fn).open(encoding='utf8') as f: return list(csv.DictReader(f))
for k,n in [('body','Vera.ttf'),('bold','VeraBd.ttf')]:
    pdfmetrics.registerFont(TTFont(k,str(Path(rl).parent/'fonts'/n)))
navy='#17344F'; teal='#006961'; rust='#A64019'; gray='#41576A'; grid='#CCDAE0'
def new(name,h):
    global c,height
    height=h
    c=Canvas(str(dest/(name+'.pdf')),pagesize=(408,h),invariant=True)
    c.setTitle(name)
def text(x,y,value,color=navy,size=10,bold=False,align='c'):
    value=str(value)
    ft='bold' if bold else 'body'
    w=pdfmetrics.stringWidth(value,ft,size)
    left=x-{'l':0,'c':w*.5,'r':w}[align]
    assert left>=0 and left+w<=408 and 0<y<=height-6,(x,y,value,w)
    c.setFont(ft,size)
    c.setFillColor(HexColor(color));c.drawString(left,y,value)
def line(x,y,x2,y2,col=grid,w=.7):
    c.setStrokeColor(HexColor(col));c.setLineWidth(w)
    c.line(x,y,x2,y2)
def rect(x,y,w,h,col):
    c.setFillColor(HexColor(col));c.rect(x,y,w,h,stroke=0,fill=1)
def mark(x,y,col,shape='o',sz=3):
    if shape=='s':rect(x-sz,y-sz,sz*2,sz*2,col)
    else:
        c.setFillColor(HexColor(col));c.circle(x,y,sz,stroke=0,fill=1)
def interval(x,y,lo,md,hi,col,shape='o'):
    line(x(lo),y,x(hi),y,col,1.6)
    for q in (lo,hi): line(x(q),y-3.6,x(q),y+3.6,col,1.4)
    mark(x(md),y,col,shape,3.1)
new('geometry',134)
for panel,xx in enumerate([21,226]):
    y=20;step=41
    if not panel:rect(xx,y,82,82,'#E0F2EF')
    for j in range(3):
        a=xx+j*step;b=y+j*step
        line(a,y,a,y+93);line(xx,b,xx+94,b)
        text(xx-8,b-3,j,gray,9.8,align='r');text(a,y-14,j,gray,9.8)
    line(xx,y,xx+102,y,gray,1.1);line(xx,y,xx,y+97,gray,1.1)
    text(xx+109,y-3,'x',gray,10.5);text(xx-1,y+101,'y',gray,10.5)
    c.setDash(4,2)
    line(xx+29,114,xx+94,49,rust,1.7)
    c.setDash()
    end=102 if panel else 20
    line(xx,102,xx+82,end,teal,2.2)
    mark(xx,102,teal,sz=3.5);mark(xx+82,end,teal,sz=3.5)
    mark(xx+41,102,rust,sz=5.4);mark(xx+41,102,'#FFFFFF',sz=2.3)
    text(xx+46,112,'(1, 2)',rust,9.5,True,'l')
    text(xx+119,88,'(b)' if panel else '(a)',navy,11,True,'l')
    text(xx+119,68,'y = 2' if panel else 'x + y = 2',teal,10.2,False,'l')
    text(xx+119,49,'x + y = 3',rust,10.2,False,'l')
line(203,7,203,127)
c.save()

new('keys',136)
for x,s,site in [(111,'relay2','a / b'),(228,'relay1','c'),(345,'probe','e')]:
    text(x,124,s,navy,10.7,True);text(x,111,site,gray,10)
line(1,106,407,106)
for idx,(name,keys) in enumerate([('K1',['a','c','e']),('K3',['a','ac','ace']),
                                 ('S1',['a','a','a']),('S1 (+1)',['a','a','e'])]):
    h=92-25.5*idx
    text(3,h-3.8,name,navy,10.4,True,'l')
    for j,(x,key) in enumerate(zip([111,228,345],keys)):
        match=('a' not in key)
        bg='#F9E8DF' if match else '#E1F1EF'
        rect(x-47,h-10,94,20,bg)
        text(x,h-3.6,key+'  /  '+key.replace('a','b'),rust if match else teal,10.8,True)
        if j<2:
            line(x+50,h,x+67,h,gray,1)
            for dy in (-3,3):line(x+62,h+dy,x+67,h,gray,1)
c.save()

raw={r['id']:r for r in read('measured/sites.csv') if r['suite']=='custom'}
new('matrix',134)
text(23,100,'(u, S)',navy,10,True)
factors=[(0,2),(0,4),(2,2),(2,4)]
for i,(u,s) in enumerate(factors):text(23,76-23*i,f'({u}, {s})',navy,10.1,True)
for d in (1,2,3):
    start=46+122*(d-1)
    text(start+57,122,f'd = {d}',navy,10.8,True)
    line(start,116,start+114,116)
    for j,key in enumerate(['I0','I1','I2','O0','O1','O2']):
        x=start+18.6*j+(j//3)*3.7
        text(x+8.6,100,key,gray,9.65,True)
        for i,(u,s) in enumerate(factors):
            y=69.5-23*i
            v=int(raw[f'u{u}_s{s}_d{d}'][key])
            rect(x,y,17.3,21,rust if v else '#EAF1F3')
            text(x+8.6,y+6.7,v,'#FFFFFF' if v else gray,10.2,bool(v))
c.save()

data={(r['group'],r['domain'],r['k'],r['round']):int(r['elapsed_ns'])/int(r['repeats'])/1000
      for r in read('measured/timing.csv')}
new('delta',130)
def X(v):return 65+(v+80)*1.38
for tick in range(-80,61,20):
    line(X(tick),21,X(tick),126,gray if tick==0 else grid,1.1 if tick==0 else .65)
    text(X(tick),6,tick,gray,9.2)
for i,(g,d) in enumerate([('course','interval'),('course','octagon'),('custom','interval'),('custom','octagon')]):
    diff=[data[g,d,'2',str(r)]-data[g,d,'0',str(r)] for r in range(1,25)]
    lo,md,hi=statistics.quantiles(diff,method='inclusive')
    col=teal if i%2==0 else navy
    h=113-i*26
    text(1,h-3.6,'Lab' if g=='course' else 'Base',col,9.9,True,'l')
    text(41,h-3.6,'I' if i%2==0 else 'O',col,10.3,True)
    interval(X,h,lo,md,hi,col,'o' if i%2==0 else 's')
    text(405,h-3.6,f'{md:+.2f}  [{lo:+.2f}, {hi:+.2f}]',col,9.8,False,'r')
line(0,74,42,74)
c.save()

new('width',185)
text(3,172,'(a)  C',navy,11,True,'l')
text(205,172,'(b)  T(S1) − T(K1)  (µs)',navy,10.8,True,'l')
line(195,0,195,182)
m={(r['group'],r['domain'],r['policy']):int(r['contexts']) for r in read('extension/summary.csv')}
v={(r['group'],r['domain']):r for r in read('extension/paired.csv') if r['comparison']=='S1-K1'}
for n in range(0,51,10):
    y=32+2.42*n
    line(22,y,136,y)
    text(16,y-3.3,n,gray,9.5,align='r')
xs=[25,60,95,130]
for p,tag,col in [('K0','K0',gray),('K1','K1',rust),('K2','K2',teal),('S1','K3, S1',navy)]:
    coords=[]
    for b,x in zip([2,4,8,16],xs):
        g=f'fan{b:02d}';count=m[g,'interval',p]
        assert count==m[g,'octagon',p]
        if p=='S1':assert count==m[g,'octagon','K3']
        coords.append((x,32+count*2.42))
    for (a,b),(u,w) in zip(coords,coords[1:]):
        line(a,b,u,w,col,1.55)
    for x,y in coords:mark(x,y,col,sz=2.45)
    text(140,coords[-1][1]-3.2,tag,col,9.8,True,'l')
for b,x in zip([2,4,8,16],xs):text(x,15,b,gray,10)
text(165,15,'B',navy,10,True)
def X(q):return 244+1.11*q
for q in (0,40,80,120):
    line(X(q),39,X(q),158,gray if not q else grid,1 if not q else .7)
    text(X(q),26,q,gray,9.5)
text(216,26,'B',navy,10,True)
for i,b in enumerate((2,4,8,16)):
    y=144-i*30
    text(216,y-3.2,b,navy,10.3,True)
    for dom,col,shape,dy in [('interval',teal,'o',5.5),('octagon',navy,'s',-5.5)]:
        row=v[f'fan{b:02d}',dom]
        lo,md,hi=[float(row[k+'_us']) for k in ('q1','median','q3')]
        interval(X,y+dy,lo,md,hi,col,shape)
for x,col,s,tag in [(278,teal,'o','I'),(328,navy,'s','O')]:
    mark(x,9,col,s,3.2);text(x+12,5.5,tag,col,10.5,True,'l')
c.save()
