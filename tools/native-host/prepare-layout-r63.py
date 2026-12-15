"""Offline compilation and independent register/memory verification for layout63."""
import argparse
import collections
import hashlib
import json
import mmap
from pathlib import Path
import struct

import capstone as cs

from native_update import ASSEMBLY_SHA256, sha256

# Method, first constant setup instruction, continuation, rbp relative to rsp
# (None means rsp-addressed temporaries), reserved bytes, number of slots.
SITES=(
    (0x1431e40,0x1431e6d,0x1437016,None,0x1748,724),
    (0x141d9e0,0x141da30,0x1420df4,128,0x1098,493),
    (0x12afcf0,0x12afd1f,0x12b1233,None,0xde8,234),
    (0x13feec0,0x13feee9,0x13ff6b4,128,0x318,79),
    (0x128f490,0x128f4a7,0x128fc03,None,0x240,68),
    (0x1400440,0x1400453,0x1400a3a,None,0x1c8,53),
    (0x143dc20,0x143dc3f,0x143e169,None,0x2a8,45),
)
GPRS='rax rcx rdx rbx rsp rbp rsi rdi r8 r9 r10 r11 r12 r13 r14 r15'.split()
X=cs.x86_const


def section(image,name):
    nt=struct.unpack_from('<I',image,60)[0]
    count=struct.unpack_from('<H',image,nt+6)[0]
    pos=nt+24+struct.unpack_from('<H',image,nt+20)[0]
    for off in range(pos,pos+40*count,40):
        if image[off:off+8].rstrip(b'\0')==name:
            length,start,size,raw=struct.unpack_from('<IIII',image,off+8)
            return start,raw,min(length,size)
    raise ValueError(name)


def contiguous(values,n):
    low=min(values)
    assert low%8==0 and sorted(values)==list(range(low,low+8*n,8))
    return low,[values[k] for k in sorted(values)]


def analyze(md,raw,spec):
    entry,start,end,fp,reserved,n=spec
    regs={}
    stack={}
    table={}
    pc=start
    for ins in md.disasm(raw,start):
        assert ins.address==pc and ins.mnemonic in ('lea','mov') and not ins.eflags
        pc+=ins.size
        dst,src=ins.operands
        assert dst.size==src.size==8
        def address(op):
            assert op.type==X.X86_OP_MEM and not op.mem.segment and not op.mem.index
            base=ins.reg_name(op.mem.base)
            if base=='rip': return 'image',pc+op.mem.disp
            assert base==('rbp' if fp else 'rsp')
            return 'stack',op.mem.disp+(fp or 0)
        if ins.mnemonic=='lea':
            area,value=address(src)
            assert area=='image' and dst.type==X.X86_OP_REG and end<=value<end+0x10000
        elif src.type==X.X86_OP_REG:
            value=regs[ins.reg_name(src.reg)]
        elif src.type==X.X86_OP_IMM:
            assert src.imm==1
            value=1
        else:
            area,key=address(src)
            assert area=='stack'
            value=stack[key]
        if dst.type==X.X86_OP_REG:
            reg=ins.reg_name(dst.reg)
            assert reg in GPRS and reg!='rsp' and not (fp and reg=='rbp')
            regs[reg]=value
        else:
            area,key=address(dst)
            target=table if area=='image' else stack
            if area=='stack':
                assert 32<=key<=reserved-8
            else:
                assert 0xe190000<=key<0xe1b0000
            assert key not in target
            target[key]=value
    assert pc==end and 'rax' in regs and 'rcx' in regs
    slot,globals_=contiguous(table,n)
    offset,locals_=contiguous(stack,n)
    assert collections.Counter(globals_)==collections.Counter(locals_)
    return dict(entry=entry,start=start,end=end,sha=hashlib.sha256(raw).hexdigest(),
                table=slot,offset=offset,stack=locals_,values=globals_,regs=regs)


def generate(game):
    assembly=game/'GameAssembly.dll'
    if sha256(assembly)!=ASSEMBLY_SHA256:
        raise ValueError('Expected standalone build 480345')
    md=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    md.detail=True
    blocks=[]
    with assembly.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as img:
        start,offset,size=section(img,b'il2cpp')
        for spec in SITES:
            entry,a,b,*_=spec
            assert start<=entry<a<b<=start+size
            prefix=list(md.disasm(img[offset+entry-start:offset+a-start],entry))
            assert prefix[-1].address+prefix[-1].size==a
            assert {'rdi','rsi'}<={i.op_str for i in prefix if i.mnemonic=='push'}
            block=analyze(md,img[offset+a-start:offset+b-start],spec)
            blocks.append(block)
    for left,right in zip(sorted(blocks,key=lambda b:b['table']),sorted(blocks,key=lambda b:b['table'])[1:]):
        assert left['table']+len(left['values'])*8<=right['table']
    return blocks


def encode(blocks,diagnostic):
    return (json.dumps(dict(diagnostic=diagnostic,blocks=blocks),sort_keys=True,separators=(',',':'))+'\n').encode()


def verify_emission(block,base,counter):
    # Separate decoder for the generated sequence. Verify stores by *address*
    # rather than assuming a correspondence between stack and table order.
    from native_layout_r63 import emit
    md=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    md.detail=True
    code=emit(block,base,counter)
    entry=base+block['start']
    end=base+block['end']
    assert len(code)==end-entry
    sp=0x2000000
    initial={name:0x5566778800000000+i for i,name in enumerate(GPRS)}
    initial['rsp']=sp
    regs=initial.copy()
    mem={counter:7353} if counter else {}
    expect={counter:7354} if counter else {}
    def relocate(value):
        return base+value if value!=1 else 1
    for address,key in ((sp+block['offset'],'stack'),(base+block['table'],'values')):
        for i,v in enumerate(block[key]):
            expect[address+8*i]=relocate(v)
    pc=entry
    copies=0
    instructions=0
    for ins in md.disasm(code,entry):
        assert ins.address==pc
        pc+=ins.size
        instructions+=1
        if ins.mnemonic=='jmp':
            assert ins.operands[0].imm==end and not ins.eflags
            break
        if ins.mnemonic=='rep movsq':
            assert bytes(ins.bytes)==b'\xf3\x48\xa5'
            n=regs['rcx']
            assert 0<n<=len(block['values'])
            for _ in range(n):
                index=regs['rsi']-entry
                assert pc-entry<index<=len(code)-8
                addr=regs['rdi']
                assert addr in expect
                mem[addr]=struct.unpack_from('<Q',code,index)[0]
                regs['rsi']+=8
                regs['rdi']+=8
            regs['rcx']=0
            copies+=1
            continue
        assert ins.mnemonic in ('lea','mov') and not ins.eflags
        def addr(op):
            assert op.type==X.X86_OP_MEM and not op.mem.index and not op.mem.segment
            name=ins.reg_name(op.mem.base)
            return (pc if name=='rip' else regs[name])+op.mem.disp
        dst,src=ins.operands
        if ins.mnemonic=='lea':
            value=addr(src)
        elif src.type==X.X86_OP_REG:
            value=regs[ins.reg_name(src.reg)]
        elif src.type==X.X86_OP_MEM:
            value=mem[addr(src)]
        else:
            assert src.type==X.X86_OP_IMM
            value=src.imm
        if dst.type==X.X86_OP_REG:
            reg=ins.reg_name(dst.reg)
            if dst.size==4:
                reg='r'+reg[1:] if reg.startswith('e') else reg.removesuffix('d')
                value &= 0xffffffff
            assert reg in regs and reg!='rsp'
            regs[reg]=value
        else:
            assert dst.size==8 and addr(dst) in expect
            mem[addr(dst)]=value
    else:
        raise ValueError('Missing continuation')
    assert copies==2 and mem==expect
    assert regs=={**initial,**{k:relocate(v) for k,v in block['regs'].items()}}
    return instructions


def verify(blocks):
    result=[]
    for b in blocks:
        lengths=[]
        for base in (0x180000000,0x7ffb42100000):
            for counter in (0,base+0x11000000):
                lengths.append(verify_emission(b,base,counter))
        assert lengths[:2]==lengths[2:]
        result.append(dict(entry=hex(b['entry']),slots=len(b['values']),bytes=b['end']-b['start'],
                           registers=len(b['regs']),operations=lengths[:2],cases=len(lengths)))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--game',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if not __debug__:
        p.error('Assertions required')
    blocks=generate(args.game)
    for b in blocks:
        print(hex(b['entry']),len(b['values']),hex(b['offset']),hex(b['table']))
    results=verify(blocks)
    args.output.mkdir()
    (args.output/'guards.json').write_bytes(encode(results,False))
    for flag,name in ((False,'layout63.plan'),(True,'trace63.plan')):
        data=encode(blocks,flag)
        (args.output/name).write_bytes(data)
        print(name,hashlib.sha256(data).hexdigest())
