exec(open('test51.py').read().split('assert \'DONE:\' in scale(16)')[0])
before=applied(json.load(open(DD+'ogfile57r300m1_30_v1.json')))
def run_cp(l):
 r=EH.Run(O+'og57cp_v3_L%d.so'%l,l,cp=model).go()
 assert not r.bad and 'DONE:' in r.text()
run_cp(16)
r,a,m=run(O+'ogfile57r300m1_30_v1_L20.so',20,*before)
assert not r.bad and 'DONE:' in r.text() and (a,m)==(AV,LM0)
run_cp(17)
assert not model.changed()
assert 'DONE:' in scale(16)
for p in sites:assert model.get(int(p['ram_address'],16),4).hex()==p['new']
assert enc(19,a,m)[1]==expected
print('57 -> stock -> 51 passed')
