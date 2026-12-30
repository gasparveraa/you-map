"""
Construye map/fronteras.json (una sola vez; la app no lo ejecuta).
  npm i @rapideditor/country-coder @geo-maps/countries-land-100m   ·   pip install numpy shapely pycountry
  base.geo.json = map/base.json (objeto «countries») pasado a GeoJSON con topojson-client
  python3 construir.py  (unos 8 minutos)  y después  python3 codificar.py .0005
"""
import json,pickle,shapely
from shapely.geometry import shape
G=json.load(open('node_modules/@geo-maps/countries-land-100m/map.geo.json'));PG=[];PN=[]
for f in G.get('features') or G['geometries']:
    s=shape(f['geometry'])
    for p in getattr(s,'geoms',[s]):PG.append(p);PN.append(f['properties'].get('A3'))
pickle.dump((PG,PN),open('osm.pkl','wb'))
import json,pickle,numpy as np,shapely,pycountry
from shapely.geometry import shape
from collections import Counter
A2={c.alpha_3:c.alpha_2 for c in pycountry.countries};A2.update({'XKX':'XK','KOS':'XK'})
class Loc:
    def __init__(s,polys,names):s.t=shapely.STRtree(polys);s.p=polys;s.n=np.array(names,dtype=object)
    def __call__(s,xy):
        xy=np.asarray(xy);i,j=s.t.query(shapely.points(xy));r=np.full(len(xy),None,dtype=object);o=np.argsort(j,kind='stable');i,j=i[o],j[o]
        u,st=np.unique(j,return_index=True)
        for g,a,b in zip(u,st,[*st[1:],len(j)]):
            shapely.prepare(s.p[g]);q=i[a:b];m=shapely.contains_xy(s.p[g],xy[q,0],xy[q,1]);r[q[m]]=s.n[g]
        return r
PG,PN=pickle.load(open('osm.pkl','rb'));print('sin código',set(n for n in PN if n not in A2))
osm=Loc(PG,[A2.get(n,n) for n in PN])
def flat(F,key):
    P=[];N=[]
    for f in F:
        if not f['geometry']:continue
        g=shape(f['geometry']);g=g if g.is_valid else g.buffer(0)
        for p in getattr(g,'geoms',[g]):
            if p.geom_type=='Polygon':P.append(p);N.append(key(f))
    return P,N
bf=json.load(open('base.geo.json'))['features'];ISO={f['properties']['iso'] for f in bf}
base=Loc(*flat(bf,lambda f:f['properties']['iso']))
cb=json.load(open('node_modules/@rapideditor/country-coder/src/data/borders.json'))['features']
import json,pickle,time,numpy as np,shapely,math
from collections import defaultdict
t0=time.time()
UP={'GP':'FR','MQ':'FR','RE':'FR','GF':'FR','YT':'FR','BQ':'NL','SJ':'NO','BV':'NO','CC':'AU','CX':'AU','TK':'NZ','UM':'US','GI':'GI'}
def k(f):
    p=f['properties'];a=p.get('iso1A2')
    if a in ISO:return a
    for g in p.get('groups',[]):
        if g in ISO and len(g)==2:return g
    if p.get('nameEn')=='Northern Cyprus':return 'CY'
    if p.get('nameEn')=='Bir Tawil':return None
    return p.get('country') or UP.get(a,a)
par={}
for f in cb:
    c=k(f);p=f['properties'].get('country')
    if c and p and p!=c:par[c]=p
par.setdefault('GI','GB')
PV=None
fix=lambda n:n if n in ISO else UP.get(n,n)
P1,N1=flat([f for f in cb if k(f)],k);PO=list(PG);NO=[fix(A2.get(n,n)) for n in PN]
def val(P,N):
    A=[];B=[]
    for p,n in zip(P,N):
        q=p if p.is_valid else shapely.make_valid(p,method='structure')
        for x in getattr(q,'geoms',[q]):
            if x.geom_type=='Polygon':A.append(x);B.append(n)
    return A,B
PO,NO=val(PO,NO);AO=[p.area for p in PO];P1,N1=val(P1,N1);print('validados',len(PO),round(time.time()-t0),flush=True);OV=defaultdict(float)
sz=.5;out={};BAD=[]
def clip(L,b):
    r=[]
    for g,n in L:
        c=shapely.intersection(g,shapely.box(*b))
        c=shapely.MultiPolygon([x for x in getattr(c,'geoms',[c]) if x.geom_type=='Polygon']) if c.geom_type!='Polygon' else c
        if not c.is_empty:r.append((c,n))
    return r
poly=lambda g:[x for x in getattr(g,'geoms',[g]) if x.geom_type=='Polygon' and x.area>1e-9]
def leaf(b,O,C):
    # si dos países se pisan en el dato original gana el territorio sobre su país y el trozo más pequeño (Llívia, Lesoto, San Marino...)
    la={n[0] for _,n in O};done=None;D={}
    for g,(n,ar) in sorted(O,key=lambda q:(0 if par.get(q[1][0]) in la else 1,PRI.get(q[1][0],1),q[1][1],q[1][0])):
        ps=poly(g if g.is_valid else shapely.make_valid(g))
        if not ps:continue
        g=shapely.unary_union(ps);g=g if done is None else g.difference(done);done=g if done is None else done.union(g);D[n]=D[n].union(g) if n in D else g
    e=defaultdict(list)
    for g,n in C:e[n]+=poly(g if g.is_valid else shapely.make_valid(g))
    E={n:shapely.unary_union(v) for n,v in e.items() if v}
    for t,g in E.items():       # territorio con código propio dentro de su país
        p=par.get(t)
        if p in D and t not in D:
            i=D[p].intersection(g)
            if i.area>0:D[p]=D[p].difference(g);D[t]=i
    R=dict(D)
    for n,g in E.items():
        q=g if done is None else g.difference(done)
        R[n]=R[n].union(q) if n in R else q
    return {n:g for n,g in R.items() if g.area>1e-9}
PRI={'RU':2}
def rec(b,O,C):
    a=set(n[0] for _,n in O);c=set(n for _,n in C);L=a|{x for x in c if not(par.get(x) in a and par.get(x)not in c and len(a)==1)}
    if not a and True:return
    if len(L)<2:return
    x0,y0,x1,y1=b
    if x1-x0<=sz+1e-9:out[(round(x0/sz),round(y0/sz))]=leaf(b,O,C);return
    mx,my=(x0+x1)/2,(y0+y1)/2
    for q in((x0,y0,mx,my),(mx,y0,x1,my),(x0,my,mx,y1),(mx,my,x1,y1)):rec(q,clip(O,q),clip(C,q))
T=shapely.STRtree(PO);U=shapely.STRtree(P1)
for x in range(-192,192,16):
    for y in range(-96,96,16):
        b=(x,y,x+16,y+16);B=shapely.box(*b);O=clip([(PO[i],(NO[i],AO[i])) for i in T.query(B)],b);C=clip([(P1[i],N1[i]) for i in U.query(B)],b);rec(b,O,C)
    print(x,len(out),round(time.time()-t0),flush=True)
print('pisan',sorted(((round(v,3),k) for k,v in OV.items()),reverse=True)[:40]);pickle.dump((out,P1,N1),open('tiles.pkl','wb'))
