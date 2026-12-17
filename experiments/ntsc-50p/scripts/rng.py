import sys,bisect
lines=open(sys.argv[1]).read().split('\n')
addrs=[int(l.split(' ',1)[0],16) for l in lines if l]
for a in sys.argv[2:]:
    s,n=a.split(':'); s=int(s,16); n=int(n,16)
    i=bisect.bisect_left(addrs,s-n); j=bisect.bisect_right(addrs,s+n)
    print('=== ',hex(s)); print('\n'.join(lines[i:j]))
