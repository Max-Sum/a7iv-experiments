"""A7 IV 6.02 NTSC OG cleanup. Based on Arcane Lantern https://github.com/ArcaneLantern GPL-3.0-only.
Run from Windows with the kit's Python. Never imports a live apply wrapper.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

PROFILES = {
    '4k': ('ogsq880ntsc_v1','outsz2560_v1','ogfile2560_hs_s_30_v1'),
    'A': ('og57n880ntsc_v1','outsz2560_v1','ogfile2560_hs_s_30_v1'),
    '4992': ('og4992n880ntsc_v1','og4992cp_v1','ogfile4992_30_v1'),
    '5376': ('og5376n880ntsc_v1','og5376cp_v1','ogfile5376_30_v1'),
    '5760': ('og57n880ntsc_v1','og57cp_v3','ogfile57r300m1_30_v1'),
}
for size in ('5248','5248x3520','5248x3648','5376x3520'):
    PROFILES[size]=(f'og{size}n880ntsc_v1',f'og{size}cp_v1',f'ogfile{size}_30_v1')
PINS = json.loads(Path(__file__).with_name('pins.json').read_text())
FACTS = {20:'level1920',17:'level1617',6:'level56',14:'level1314'}

def plan(profile):
    sensor, scaler, encoder = PROFILES[profile]
    return [(20,'lcdcycle_v7'),(17,'lcdfill_v2'),(20,encoder),
            (17,scaler),(6,sensor),(14,'dmmwb4688_v1')]

def check_files(folder, pairs):
    bad=[]
    for level,name in pairs:
        filename=f'libJit_level{level}_{name}.so'
        path=folder/'helper'/filename
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=PINS[filename]:
            bad.append(filename)
    return bad

def classify(text,level,name):
    if level==8:
        m=re.search(r'^Level 8: complete\. Stored record: (\w+)\. The 13 table sites: (\d+) stock, (\d+) changed, 0 other\s*$',text,re.M)
        if m and m.groups()==('stock','13','0'):return 'stock'
        if m and m.groups()==('changed','0','13'):return 'applied'
    if level==18:
        lines=[s for s in text.splitlines() if s.startswith(f'Level 18 ({name}): verdict ')]
        if len(lines)==1 and 'reported:' not in lines[0]:
            line=lines[0]
            counts=re.findall(r'guards (\d+) as in the file, 0 not; sites (\d+) stock, (\d+) target, 0 other',line)
            expected=[('45','149'),('13','6')] if name.startswith('ogfile2560_') else [('45','437'),('41','14')]
            if 'verdict READY.' in line and counts==[(g,n,'0') for g,n in expected]:return 'stock'
            if 'verdict APPLIED.' in line and counts==[(g,'0',n) for g,n in expected]:return 'applied'
    return 'unknown'

def wait_drive(a):
    for _ in range(15):
        if a.usb_state()=='drive':return
        time.sleep(1)
    raise SystemExit('未检测到大容量存储模式的相机。请检查 USB 连接。')

def verify(a,folder,checks):
    states=[]
    for level,name in checks:
        wait_drive(a)
        cmd=[sys.executable,'-I','-B',str(Path(__file__).resolve()),'--kit',str(folder),'--probe',str(level),name]
        r=subprocess.run(cmd,cwd=folder,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        text=r.stdout.decode('utf8','replace')
        state=classify(text,level,name) if r.returncode==0 else 'unknown'
        print(name,state,flush=True)
        if state=='unknown':print(text[-1200:])
        states.append(state)
    return states

def prepare(a,pairs):
    c,R,osn=a.one_session_modules()
    steps=[]
    for level,name in pairs:
        f=f'libJit_level{level}_{name}.so'
        R.DESIGN_LIBS.setdefault(name,{})[level]=(f,PINS[f])
        steps.append((level,name,PINS[f],FACTS[level],'restore '+name))
    a.check_libraries(steps)
    ad=osn.DesignAdapter(R,c)
    _,bad=osn.selftest(steps,osn.libraries(steps,ad),ad)
    if bad:raise SystemExit(str(bad))
    print('六步回退模拟通过。')
    return steps

def main():
    p=argparse.ArgumentParser(description='A7 IV 6.02 NTSC Open Gate RAM 恢复与检查')
    p.add_argument('profile',choices=PROFILES,nargs='?',default=None)
    p.add_argument('--kit',type=Path,default=Path('C:/a7iv')/'a7iv-open-gate-test/windows/tools/camera_tests/CT6_memory_read_check')
    modes=p.add_mutually_exclusive_group()
    modes.add_argument('--check',action='store_true',help='只检查传感器和编码器')
    modes.add_argument('--undo',action='store_true',help='仅在六个回退库齐全且预检匹配时尝试回退')
    modes.add_argument('--offline',action='store_true',help='只核对本机文件，不接触 USB')
    modes.add_argument('--probe',nargs=2,help=argparse.SUPPRESS)
    args=p.parse_args()
    if args.profile is None and not args.probe:
        if args.check or args.undo or args.offline:
            p.error('请指定 NTSC OG 配置，例如 5376。')
        print('通用 RAM 补丁清除（包括 PAL 和 NTSC）。请先结束其他实验，停止录像并等待写卡结束。')
        print('关闭相机，断开 USB、外接电源，取出电池。')
        input('已断电后按回车开始计时。')
        time.sleep(10)
        print('已计时 10 秒。装回电池后开机。本模式不连接相机，不验证恢复结果。')
        return 0
    args.profile=args.profile or '5376'
    folder=args.kit.resolve()
    sensor,_,encoder=PROFILES[args.profile]
    checks=[(8,sensor),(18,encoder)]
    pairs=plan(args.profile)
    missing=check_files(folder,pairs)
    if args.offline:
        print('检查库缺失或校验失败:',check_files(folder,checks))
        print('回退库缺失或校验失败:',missing)
        if missing or check_files(folder,checks):return 2
    if not (folder/'open_gate_apply.py').is_file():raise SystemExit('未找到工具包，请用 --kit 指定 CT6_memory_read_check 目录。')
    sys.path.insert(0,str(folder))
    import open_gate_apply as a
    if args.probe:
        level,name=args.probe
        level=int(level)
        if level not in (8,18) or name not in {x[0 if level==8 else 2] for x in PROFILES.values()}:
            raise SystemExit('Invalid probe')
        if check_files(folder,[(level,name)]):raise SystemExit('Probe unavailable')
        _,R,_=a.one_session_modules()
        filename=f'libJit_level{level}_{name}.so'
        R.DESIGN_LIBS.setdefault(name,{})[level]=(filename,PINS[filename])
        sys.argv=['ct6_level1_run.py','--go','--firmware-shown','6.02','--level',str(level),'--design',name,'--library-sha256',PINS[filename]]
        clear=a.last_result_sha()
        if clear:sys.argv.extend(['--clear-result',clear])
        return R.main()
    if args.offline:
        prepare(a,pairs)
        return 0
    print('仅适用于 ILCE-7M4 6.02 NTSC。请停止录像、等待写卡结束，并确保没有其他程序使用相机。')
    if args.undo and missing:
        print('拒绝部分回退。以下库缺失或校验失败:',*missing,sep='\n')
        print('不带 --undo 运行可引导断电清除。')
        return 2
    if not args.check and not args.undo:
        print('断开 USB 和外接电源，关机后拔出电池。断电会清除所有临时 RAM 补丁。')
        input('已拔出电池后按回车开始计时。')
        time.sleep(10)
        input('装回电池，照片档开机，连接 USB 大容量存储。确认固件为 6.02 后按回车复查。')
    unavailable=check_files(folder,checks)
    if unavailable:
        print('无法验证，检查库缺失或校验失败:',*unavailable,sep='\n')
        return 2
    states=verify(a,folder,checks)
    if args.undo and states==['applied','applied']:
        print('仅限照片档。若已进过视频档，请取消并冷启动。')
        if input('确认当前配置，输入 '+args.profile+' 回退全部六步: ').strip()!=args.profile:return 2
        steps=prepare(a,pairs)
        wait_drive(a)
        try:
            a.one_session_apply(steps,'6.02','NTSC',a.last_result_sha())
        except BaseException:
            print('回退未确认完成。请勿录像，断电冷启动后重新检查。')
            raise
        states=verify(a,folder,checks)
    if states!=['stock','stock']:
        print('未确认恢复原厂。请勿录像，断电冷启动后重查。')
        return 1
    print('传感器与编码器检查均为原厂值。未独立检查 LCD、C3、输出缓冲区或其他实验。')
    return 0

if __name__=='__main__':sys.exit(main())
