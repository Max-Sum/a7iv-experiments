import av, numpy as np, xxhash, sys, collections as co, json, time
c=av.open(sys.argv[1])
v=c.streams.video[0]
v.codec_context.thread_type='FRAME'
v.codec_context.thread_count=16
v.codec_context.options={'err_detect':'explode'}
seen=set()
bad=co.Counter()
dims=co.Counter()
st=time.time()
prev=None
diff=[]
gray=[]
for i,f in enumerate(c.decode(v)):
    if f.is_corrupt: bad['corrupt']+=1
    if f.pts!=i*1001: bad['pts']+=1
    dims[str((f.width,f.height,f.format.name))]+=1
    h=xxhash.xxh3_128()
    for plane in f.planes:
        x=np.frombuffer(plane,np.uint8).reshape(plane.height,plane.line_size)[:,:plane.width*2]
        h.update(np.ascontiguousarray(x))
    digest=h.digest()
    if digest in seen: bad['duplicates']+=1
    seen.add(digest)
    y=f.planes[0]
    sm=np.frombuffer(y,np.uint16).reshape(y.height,-1)[8::16,8:f.width:16].astype(np.int16)
    if prev is not None: diff.append(float(np.abs(sm-prev).mean()))
    gray.append(float(sm.std()))
    prev=sm
    if i%1500==0: print(i,round(time.time()-st,2),bad,flush=True)
print(json.dumps(dict(frames=i+1,unique=len(seen),bad=dict(bad),dims=dict(dims),min_diff=min(diff),min_at=int(np.argmin(diff))+1,median_diff=float(np.median(diff)),min_std=min(gray),seconds=time.time()-st)),flush=True)
