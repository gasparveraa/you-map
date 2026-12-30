import pickle,json,numpy as np,shapely,sys,gzip,math
from collections import Counter,defaultdict
out,P1,N1=pickle.load(open('tiles.pkl','rb'));TOL=float(sys.argv[1]) if len(sys.argv)>1 else .0004
def ev(v):
    v=v<<1 if v>=0 else ~(v<<1);s=''
    while v>=32:s+=chr((32|(v&31))+63);v>>=5
    return s+chr(v+63)
def ring(c,x0,y0,q=1e4):
    p=np.rint((c-[x0,y0])*q).astype(int);a=b=0;s='';last=None;n=0
    for x,y in p[:-1]:
        if last==(x,y):continue
        s+=ev(int(x-a))+ev(int(y-b));a,b=x,y;last=(x,y);n+=1
    return s if n>2 else None
T={};nv=0
for (i,j),R in out.items():
    if not R:continue
    N=sorted(R,key=lambda n:-R[n].area)
    G=[R[n] for n in N]
    try:S=shapely.coverage_simplify(G,TOL)
    except Exception:S=shapely.simplify(G,TOL/2)
    x0,y0=i*.5,j*.5;D=N[0];it=[D]
    for n,g in zip(N[1:],S[1:]):
        rs=[]
        for p in getattr(g,'geoms',[g]):
            if p.geom_type!='Polygon' or p.area<2e-8:continue
            for r in [p.exterior,*p.interiors]:
                s=ring(shapely.get_coordinates(r),x0,y0)
                if s:rs.append(s);nv+=len(r.coords)
        if rs:it.append([n,*rs])
    if len(it)>1 or True:T[f'{i},{j}']=it
g=defaultdict(list)
for p,n in zip(P1,N1):
    for r in [p.exterior,*p.interiors]:
        s=ring(shapely.get_coordinates(r),0,0,1e3)
        if s:g[n].append(s)
J=json.dumps({'v':1,'g':g,'t':T},separators=(',',':'),ensure_ascii=True);open('fronteras.json','w').write(J);print('casillas',len(T),'vértices',nv,'KB',len(J)//1024,'comprimido',len(gzip.compress(J.encode()))//1024)
