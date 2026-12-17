"""Find inline references to a PRM slot: adrp/add base then add #imm,lsl#12 and #lo accesses. usage: slotrefs.py BASE_PAGE BASE_LO HI12 LO"""
import sys,re
pg,blo,hi,lo=sys.argv[1:5]
win=[];hits=[]
for line in open('work/ap.asm'):
    win.append(line)
    if len(win)>8: win.pop(0)
    if ('#%s]'%lo in line or ('#%s'%lo in line and line.split(' ')[1]=='add')) and any(('#%s, lsl #12'%hi) in w for w in win) and any(('#%s'%blo) in w for w in win):
        hits.append(line.split(' ')[0])
print(len(hits)); print(' '.join(hits))
