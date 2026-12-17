import av,sys,collections as co
c=av.open(sys.argv[1])
pts=[[],[],[]]
tags=co.Counter()
sizes=co.Counter()
for p in c.demux():
 if not p.size:continue
 k=p.stream.index
 pts[k].append((p.pts,p.duration))
 if k==2:
  b=bytes(p); j=b.find(bytes.fromhex('e5180004'))
  tags[int.from_bytes(b[j+4:j+8],'big') if j>=0 else None]+=1
 if k==0:sizes[p.pts//30000]+=p.size
for i,t in enumerate(pts):
 t.sort()
 print(i,len(t),t[0],t[-1],sum(a+d!=b for (a,d),(b,_) in zip(t,t[1:])),co.Counter(d for _,d in t).most_common(5))
print(tags.most_common(10))
print('Mbps per full second',min(sizes[j] for j in range(max(sizes)))*8e-6,max(sizes[j] for j in range(max(sizes)))*8e-6)
