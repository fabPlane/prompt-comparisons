import math,re,json,collections,csv,pathlib
base=pathlib.Path('exports/cam')
board=open('board.kicad_pcb').read()
rings=[]
for fn in ['F_Cu.gtl','B_Cu.gbl']:
 s=(base/'gerbers'/('board-'+fn)).read_text()
 aps={k:(float(a),float(b)) for k,a,b in re.findall(r'%ADD(\d+)O,([0-9.]+)X([0-9.]+)\*%',s)}
 pads={}
 for l in s.splitlines():
  if re.match(r'D\d+\*',l): d=l[1:-1]
  m=re.fullmatch(r'X(-?\d+)Y(-?\d+)D03\*',l)
  if m and d in aps:pads[tuple(int(i)/1e6 for i in m.groups())]=aps[d]
 rings.append(pads)
for kind in ('PTH','NPTH'):
 s=(base/'drill'/('board-'+kind+'.drl')).read_text()
 tools=dict(re.findall(r'^(T\d+)C([\d.]+)',s,re.M))
 hits=[];slots=[]
 for l in s.splitlines():
  if l in tools:d=float(tools[l])
  m=re.fullmatch(r'(G00|G01)?X([-\d.]+)Y([-\d.]+)',l)
  if m:
   a,x,y=m.groups();x,y=float(x),float(y)
   if a=='G00':u,v=x,y
   elif a=='G01':
    assert y==v and d==.6
    key=(round((x+u)/2,4),y)
    for pads in rings:
     L,W=pads[key];assert min(W-d,L-d-abs(x-u))>.499
    slots.append((key,round(abs(x-u)+d,3),d))
   else:hits.append((round(x,3),round(-y,3),d))
 if kind=='PTH':
  exp=[(round(float(x),3),round(float(y),3),float(d)) for x,y,d in re.findall(r'\(via\s+\(at ([\d.]+) ([\d.]+)\)\s+\(size [\d.]+\)\s+\(drill ([\d.]+)\)',board)]+[(106.75,14,2.2)]
  assert len(slots)==4
 else:exp=[(28.5,24,1.1),(28.5,4,1.6)]
 assert sorted(hits)==sorted(exp)
 print(kind,len(hits),'round holes matched, slots (Gerber XY, length, width)',slots)
edge=(base/'gerbers/board-Edge_Cuts.gm1').read_text()
p=[(int(x)/1e6,-int(y)/1e6)for x,y in re.findall(r'X(-?\d+)Y(-?\d+)D0[12]\*',edge)]
assert sorted(p)==sorted([(0,0),(110,0),(0,28),(110,28)]*2)
assert sorted(math.dist(a,b)for a,b in zip(p[::2],p[1::2]))==[28,28,110,110]
print('Edge centreline 110 x 28 mm')
report=json.load(open('reports/drc.json'))
pairs=report['electrical']['pairs']
ns={a['net']:a for p in pairs for a in [p['negative'],p['positive']]}
with open('reports/pairs.csv','w')as f:
 w=csv.writer(f);w.writerow(['Path','P mm','N mm','Skew mm','Vias per conductor','Series capacitors'])
 for a,b,cap in [('PT0','PCIE_TX0','C1 C2'),('PT1','PCIE_TX1','C3 C4'),('','PCIE_RX0',''),('','PCIE_RX1',''),('','REFCLK',''),('UT1','USB_TX1','C5 C6'),('UT2','USB_TX2','C7 C8'),('','USB_RX1',''),('','USB_RX2',''),('','USB_D','branched')]:
  items=[[ns[n+e] for n in [a,b] if n]for e in (['+','-'] if b=='USB_D' else ['_P','_N'])]
  x,y=[sum(i['mm']for i in r) for r in items];v,z=[sum(i['vias']for i in r)for r in items];assert v==z
  w.writerow([b,round(x,4),round(y,4),round(abs(x-y),4),v,cap])
cam=report['cam'];assert not(cam['opens']or cam['shorts']or cam['missingCount']or any(i['below']for i in cam['gaps']))
print(cam['probes'],'clean CAM probes, prior to drill subtraction')
