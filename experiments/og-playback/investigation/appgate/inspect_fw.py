"""Offline ELF range, call, string, and relocation inspection for the two 6.02 DSOs."""
import re
import struct
import subprocess
import sys
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from elftools.elf.elffile import ELFFile

REPO = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
FW = REPO / 'firmware'
MD = Cs(CS_ARCH_ARM64, CS_MODE_ARM)


class Image:
    def __init__(self, name):
        self.path = FW / (name + '.so')
        self.raw = self.path.read_bytes()
        self.elf = ELFFile(self.path.open('rb'))
        self.loads = [(s['p_vaddr'], s['p_offset'], s['p_filesz'])
                      for s in self.elf.iter_segments('PT_LOAD')]
        symbols = list(self.elf.get_section_by_name('.dynsym').iter_symbols())
        names = subprocess.check_output(['c++filt'], input=''.join(
            s.name + '\n' for s in symbols), text=True).splitlines()
        self.names = {s['st_value']: n for s, n in zip(symbols, names) if s['st_value']}
        self.sizes = {s['st_value']: s['st_size'] for s in symbols if s['st_value']}
        plt = self.elf.get_section_by_name('.plt')['sh_addr'] + 32
        for i, rel in enumerate(self.elf.get_section_by_name('.rela.plt').iter_relocations()):
            self.names[plt + i * 16] = names[rel['r_info_sym']] + '@plt'

    def offset(self, va):
        for base, off, size in self.loads:
            if base <= va < base + size:
                return off + va - base
        raise ValueError(hex(va))

    def read(self, va, n):
        off = self.offset(va)
        return self.raw[off:off+n]

    def string(self, va):
        try:
            b = self.read(va, 260).split(b'\0')[0]
        except ValueError:
            return ''
        return b.decode() if len(b) >= 4 and b.isascii() and b.decode().isprintable() else ''

    def dis(self, va, size, pattern=None):
        # Annotate local ADRP/ADD pairs only. Drop assignments across control flow.
        pages = {}
        for pc, n, op, args in MD.disasm_lite(self.read(va, size), va):
            note = ''
            if op in ('b', 'bl'):
                note = self.names.get(int(args[1:], 0), '')
            if op in ('b', 'bl', 'blr', 'br', 'ret') or op.startswith('b.'):
                pages.clear()
            if op == 'adrp':
                r, val = args.split(', #')
                pages[r] = int(val, 0)
            elif op == 'add' and ', #' in args:
                regs = args.split(', ')
                if len(regs) == 3 and regs[1] in pages:
                    a = pages[regs[1]] + int(regs[2][1:], 0)
                    note = f'{a:x} {self.string(a)}'
            if op != 'adrp' and not op.startswith(('st', 'cmp', 'tst')):
                for reg in args.split(', ')[:2 if op == 'ldp' else 1]:
                    pages.pop('x' + reg[1:], None)
            line = f'{pc:07x} {op} {args} {note}'.rstrip()
            if not pattern or re.search(pattern, line):
                print(line)

    def calls(self, targets):
        t = self.elf.get_section_by_name('.text')
        for i, (w,) in enumerate(struct.iter_unpack('<I', t.data())):
            if w & 0x7c000000 == 0x14000000:
                pc = t['sh_addr'] + i * 4
                dest = pc + ((w & 0x1ffffff) - (w & 0x2000000)) * 4
                if dest in targets:
                    print(f'{pc:x} {"bl" if w>>31 else "b"} {dest:x} {self.names.get(dest, "")}')

    def refs(self, targets):
        for addr, kind, value in struct.iter_unpack('<QQq', self.elf.get_section_by_name('.rela.dyn').data()):
            if kind == 1027 and value in targets:
                print(f'{addr:x} -> {value:x}')


if __name__ == '__main__':
    which, action, *args = sys.argv[1:]
    im = Image({'a': 'appFw', 'm': 'libmpr'}.get(which, which))
    if action == 'sym':
        for a, s in sorted(im.names.items()):
            if re.search(args[0], s, re.I):
                print(f'{a:x} {im.sizes.get(a, 0):x} {s}')
    elif action in ('calls', 'refs'):
        getattr(im, action)({int(x, 16) for x in args})
    elif action == 'dis':
        addr = int(args[0], 16)
        im.dis(addr, int(args[1], 16) if len(args) > 1 else im.sizes[addr],
               args[2] if len(args) > 2 else None)
    elif action == 'hex':
        addr, size = (int(x, 16) for x in args)
        print(im.read(addr, size).hex(' '))
