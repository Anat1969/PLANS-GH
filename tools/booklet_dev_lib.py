import fitz, sys, json, numpy as np
import pdf_fills as PF
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from skimage import measure
from shapely.geometry import Polygon
M=PF.M; RES=0.1
def stroke_mask(page, cols, B, width=0.15):
    x0,y0,x1,y1=B; W=int((x1-x0)/RES); H=int((y1-y0)/RES)
    im=Image.new('L',(W,H),0); g=ImageDraw.Draw(im); w=max(1,int(width/RES))
    P=lambda pt:((pt.x*M-x0)/RES,(y1-(-pt.y*M))/RES)
    for d in page.get_drawings():
        c=d.get('color') if d['type']=='s' else (d.get('fill') or d.get('color'))
        if not c or tuple(round(v,2) for v in c) not in cols: continue
        for it in d['items']:
            if it[0]=='l': g.line([P(it[1]),P(it[2])],fill=255,width=w)
            elif it[0]=='c': g.line([P(it[1]),P(it[2]),P(it[3]),P(it[4])],fill=255,width=w)
            elif it[0]=='re': r=it[1]; g.rectangle([P(r.tl),P(r.br)] if False else [min(P(r.tl)[0],P(r.br)[0]),min(P(r.tl)[1],P(r.br)[1]),max(P(r.tl)[0],P(r.br)[0]),max(P(r.tl)[1],P(r.br)[1])],outline=255,width=w)
    return np.array(im)>0
def to_polys(mask, B, close=0.6, minarea=4):
    k=int(close/RES); st=np.ones((3,3),bool)
    m=ndi.binary_closing(mask,structure=st,iterations=k); m=ndi.binary_fill_holes(m); m=ndi.binary_opening(m,structure=st,iterations=2)
    x0,y0,x1,y1=B; out=[]
    lab,n=ndi.label(m)
    for i in range(1,n+1):
        comp=lab==i
        if comp.sum()*RES*RES<minarea: continue
        cs=measure.find_contours(np.pad(comp,1).astype(float),0.5)
        c=max(cs,key=len)
        P=Polygon([(x0+(q[1]-1)*RES, y1-(q[0]-1)*RES) for q in c]).buffer(0).simplify(0.15)
        if P.area>=minarea: out.append(P)
    return out
def blobs(mask, B, dil=0.3):
    m=ndi.binary_dilation(mask,iterations=int(dil/RES)); m=ndi.binary_fill_holes(m)
    lab,n=ndi.label(m); x0,y0,x1,y1=B; out=[]
    for i,sl in enumerate(ndi.find_objects(lab),1):
        comp=lab[sl]==i; a=comp.sum()*RES*RES; dia=2*np.sqrt(a/np.pi)
        cy,cx=ndi.center_of_mass(comp); out.append((x0+(sl[1].start+cx)*RES, y1-(sl[0].start+cy)*RES, dia))
    return out
def georef_page(page, T):
    import itertools, numpy as np
    from booklet_geo import page_lots, fit
    from shapely.affinity import affine_transform
    L=page_lots(page); best=None
    for perm in itertools.permutations(range(len(T))):
        R,t=fit([q.centroid.coords[0] for q in L],[T[i].centroid.coords[0] for i in perm])
        e=np.mean([np.hypot(*(R@np.array(L[k].centroid.coords[0])+t-np.array(T[perm[k]].centroid.coords[0]))) for k in range(len(T))])
        if best is None or e<best[0]: best=(e,perm,R,t)
    e,perm,R,t=best
    return L,(lambda g: affine_transform(g,[R[0,0],R[0,1],R[1,0],R[1,1],t[0],t[1]])),e
def split_lane(big, lots, band=11.0):
    import math
    from shapely.affinity import rotate
    from shapely.geometry import box
    mr=lots.minimum_rotated_rectangle; cs=list(mr.exterior.coords)
    e=max([(math.dist(cs[i],cs[i+1]),i) for i in range(4)])[1]; a=math.degrees(math.atan2(cs[e+1][1]-cs[e][1],cs[e+1][0]-cs[e][0]))
    o=lots.centroid; r=lambda g,s=1: rotate(g,-a*s,origin=o)
    B=r(big); L=r(lots); x0,y0,x1,y1=L.bounds
    bot=B.intersection(box(x0-50,y0-5,x1+50,y0+band)); top=B.intersection(box(x0-50,y1-band,x1+50,y1+5))
    laneR=bot if bot.area>top.area else top
    lane=r(laneR,-1); rest=B.difference(laneR.buffer(0.3))
    ramps=[r(g,-1) for g in getattr(rest,'geoms',[rest]) if g.area>60]
    return lane, ramps
