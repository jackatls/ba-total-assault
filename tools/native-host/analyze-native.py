"""Local native-call inventory. Does not execute a battle or emit game assets."""
import argparse
import bisect
import ctypes as C
import importlib.util
import json
from pathlib import Path

from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_IMM

spec = importlib.util.spec_from_file_location('restore_setting', Path(__file__).with_name('restore-setting.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
P = C.c_void_p


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--game', type=Path, required=True)
    parser.add_argument('--root-type', default='MX.Visual.Battles.O8f21dd90e67fff9582ce4c4bcb9a1629bd328d2a99a6a6c561d20a404b87ff56')
    parser.add_argument('--root-method', default='Initialize')
    parser.add_argument('--rva', action='append', default=[], help='Inspect the method containing this hexadecimal RVA')
    args = parser.parse_args()
    runtime = module.Runtime(args.game.resolve())
    api = runtime.api
    domain = api('domain_get', P)()
    count = C.c_size_t()
    assemblies = api('domain_get_assemblies', C.POINTER(P), P, C.POINTER(C.c_size_t))(domain, C.byref(count))
    image_of = api('assembly_get_image', P, P)
    class_count = api('image_get_class_count', C.c_size_t, P)
    klass_at = api('image_get_class', P, P, C.c_size_t)
    class_name = api('class_get_name', C.c_char_p, P)
    namespace = api('class_get_namespace', C.c_char_p, P)
    method_next = api('class_get_methods', P, P, C.POINTER(P))
    method_name = api('method_get_name', C.c_char_p, P)
    parameters = api('method_get_param_count', C.c_uint32, P)
    mapping, roots = {}, []
    for i in range(count.value):
        image = image_of(assemblies[i])
        for j in range(class_count(image)):
            klass = klass_at(image, j)
            fullname = namespace(klass).decode() + '.' + class_name(klass).decode()
            iterator = P()
            while method := method_next(klass, C.byref(iterator)):
                address = P.from_address(method).value
                if not address:
                    continue
                name = method_name(method).decode()
                mapping.setdefault(address, []).append(fullname + '::' + name + '/' + str(parameters(method)))
                if fullname == args.root_type and (args.root_method == '*' or name == args.root_method):
                    roots.append(address)
    addresses = sorted(mapping)
    for rva in args.rva:
        index=bisect.bisect_right(addresses, runtime.dll._handle+int(rva,16))-1
        if index>=0:
            roots.append(addresses[index])
    disassembler = Cs(CS_ARCH_X86, CS_MODE_64)
    disassembler.detail = True
    base = runtime.dll._handle
    def inspect(address, include_instructions=False):
        next_index = bisect.bisect_right(addresses, address)
        size = min(16384, addresses[next_index] - address) if next_index < len(addresses) else 1024
        calls, instructions = [], []
        for insn in disassembler.disasm(C.string_at(address, size), address):
            instructions.append({'rva': hex(insn.address-base), 'instruction': insn.mnemonic + ' ' + insn.op_str})
            if insn.mnemonic in ('call', 'jmp') and insn.operands and insn.operands[0].type == X86_OP_IMM:
                target = insn.operands[0].imm
                calls.append({'rva': hex(target-base), 'names': mapping.get(target, []), '_address': target})
        return {'rva': hex(address-base), 'names': mapping[address], 'size': size, 'calls': calls,
                **({'instructions': instructions} if include_instructions else {})}
    result, inspected = [], set()
    for root in roots:
        first = inspect(root, True)
        result.append(first)
        inspected.add(root)
        for call in first['calls']:
            address = call['_address']
            if address in mapping and address not in inspected:
                result.append(inspect(address, True))
                inspected.add(address)
    for item in result:
        for call in item['calls']:
            del call['_address']
    print(json.dumps({'root_type': args.root_type, 'root_method': args.root_method, 'mapped_addresses': len(mapping),
                      'methods': result, 'scope': 'direct native calls only; indirect/dynamic dependencies not complete'}, indent=2))


if __name__ == '__main__':
    main()
