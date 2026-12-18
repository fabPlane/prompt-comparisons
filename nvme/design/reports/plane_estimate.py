"""Approximate 3 A plane-only resistance from filled L3 polygons using square resistors.
Run from the project directory with numpy, scipy and shapely 2."""
import numpy as np, re, shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import laplacian
from scipy.sparse.linalg import spsolve
from shapely.geometry import Polygon
board=open('board.kicad_pcb').read()
paths={
'VBUS':([(6.89,20.35),(6.89,22.85),(8.36,20.26),(8.42,22.78)],[(x,y) for x in [2.83,4.45] for y in [12.6,13.65]]),
'+3V3':([(x,3.63) for x in [.9,1.6,2.25]],[(29.095 if i in [2,14,18,72] else 29.525,14-(i-38)*.25) for i in [2,4,12,14,16,18,70,72,74]])}
for zone in board.split('\n\t(zone\n')[1:]:
 if '(layer "In2.Cu")' not in zone.split('(polygon')[0]: continue
 n=zone.split('(net "')[1].split('"')[0]
 if n not in paths:continue
 regions=[]
 for f in zone.split('(filled_polygon')[1:]:
  xy=re.findall(r'\(xy ([\d.\-]+) ([\d.\-]+)\)',f.split('\n\t\t)')[0])
  regions.append(Polygon([(float(x),float(y))for x,y in xy]).buffer(0))
 plane=shapely.union_all(regions)
 src,dst=paths[n]
 for step in [.1,.06,.04]:
  xx,yy=np.meshgrid(np.arange(0,38,step),np.arange(0,28,step))
  ok=shapely.contains_xy(plane,xx,yy)
  ix=np.full(ok.shape,-1,int);ix[ok]=np.arange(ok.sum())
  r,c=np.array([(ix,np.roll(ix,1,k)) for k in (0,1)]).transpose(1,0,2,3).reshape(2,-1)
  both=(r>=0)&(c>=0)
  mat=coo_matrix((np.ones(both.sum()),(r[both],c[both])),shape=(int(ok.sum()),)*2)
  L=laplacian(mat+mat.T).tocsr()
  terminal=np.zeros(ok.sum(),int)
  for j,ls in enumerate([src,dst],1):
   for x,y in ls:
    nodes=ix[ok&((xx-x)**2+(yy-y)**2<.19**2)]
    assert len(nodes)>0
    terminal[nodes]=j
  unk=terminal==0
  V=(terminal==1).astype(float)
  V[unk]=spsolve(L[unk,:][:,unk],-(L@V)[unk])
  conductance=(L@V)[terminal==1].sum()
  resistance=1.724e-8/15.2e-6/conductance
  print('%s  grid %.2f mm  %.3f mOhm  %.2f mV at 3 A  %.1f mW'%(n,step,resistance*1e3,resistance*3000,resistance*9000),flush=True)
