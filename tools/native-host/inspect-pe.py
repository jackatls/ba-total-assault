"""Read PE imports/exports without executing client code; JSON to stdout."""
import argparse
import hashlib
import json
import pathlib
import struct


def inspect(path):
    data = path.read_bytes()
    def u16(offset): return struct.unpack_from('<H', data, offset)[0]
    def u32(offset): return struct.unpack_from('<I', data, offset)[0]
    pe = u32(0x3c)
    if data[pe:pe + 4] != b'PE\0\0':
        raise ValueError('Not a PE image')
    optional = pe + 24
    magic = u16(optional)
    if magic not in (0x10b, 0x20b):
        raise ValueError('Unsupported optional header')
    directories = optional + (112 if magic == 0x20b else 96)
    sections = []
    start = optional + u16(pe + 20)
    for i in range(u16(pe + 6)):
        at = start + 40 * i
        sections.append((u32(at + 12), max(u32(at + 8), u32(at + 16)), u32(at + 20)))
    def offset(rva):
        for base, size, raw in sections:
            if base <= rva < base + size:
                return raw + rva - base
        if rva < u32(optional + 60):
            return rva
        raise ValueError(f'Unmapped RVA {rva:x}')
    def string(rva):
        at = offset(rva)
        return data[at:data.index(b'\0', at)].decode('ascii', errors='replace')
    imports = []
    import_rva = u32(directories + 8)
    if import_rva:
        at = offset(import_rva)
        while any(data[at:at + 20]):
            imports.append(string(u32(at + 12)))
            at += 20
    exports = []
    export_rva = u32(directories)
    if export_rva:
        at = offset(export_rva)
        count, names = u32(at + 24), offset(u32(at + 32))
        exports = [string(u32(names + 4 * i)) for i in range(count)]
    return {'path': str(path.resolve()), 'sha256': hashlib.sha256(data).hexdigest(),
            'machine': hex(u16(pe + 4)), 'imports': imports, 'exports': exports,
            'scope': 'static PE imports/exports only; dynamic calls and assets not covered'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('images', nargs='+', type=pathlib.Path)
    args = parser.parse_args()
    print(json.dumps([inspect(path) for path in args.images], indent=2))
