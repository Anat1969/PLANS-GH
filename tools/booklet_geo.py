import json, sys, importlib.util, numpy as np, fitz
from pdf_fills import M
from shapely.geometry import LineString, Polygon, shape
from shapely.ops import unary_union, polygonize
spec = importlib.util.spec_from_file_location('am', __import__('os').path.join(__import__('os').path.dirname(__file__), 'auto-model.py')); am = importlib.util.module_from_spec(spec); spec.loader.exec_module(am)
def page_lots(p):
    segs = []
    for g in p.get_drawings():
        c = g.get('color') or g.get('fill')
        if not c or tuple(round(x, 2) for x in c) not in ((0.0, 0.25, 1.0), (0.0, 0.24, 0.98)): continue
        for it in g['items']:
            if it[0] == 'l':
                L = LineString([(it[1].x*M, -it[1].y*M), (it[2].x*M, -it[2].y*M)])
                if L.length > 3: segs.append(L)
    return sorted([q for q in polygonize(unary_union(segs)) if q.area > 500], key=lambda q: -q.centroid.y)
def taba_lots(bt, e0, n0):
    G = shape(bt['geometry'])
    return [Polygon([np.array(am.wgs2itm(q[1], q[0])) - [e0, n0] for q in g.exterior.coords]) for g in G.geoms]
def fit(A, B):   # rigid 2D (rotation + translation) A->B by centroids, Kabsch
    a = np.array(A); b = np.array(B); ca, cb = a.mean(0), b.mean(0)
    H = (a-ca).T @ (b-cb); U, S, Vt = np.linalg.svd(H); R = Vt.T @ U.T
    if np.linalg.det(R) < 0: Vt[-1] *= -1; R = Vt.T @ U.T
    t = cb - R @ ca; return R, t
