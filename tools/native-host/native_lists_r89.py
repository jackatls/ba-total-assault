"""Install the R89 reference-list kernel in a verified, idle standalone worker."""
import ctypes as C
import hashlib
import struct
import threading

from native_update import P, verify_native_image, entry_trampoline, write_code

OPS='open move item add init box grow drop find every apply remove set'.split()
FIELDS='started finished sizes nonnull order'.split()
# RVA, complete body size, original unwind record, unwind codes,
# relocatable instructions through the prologue, full method digest.
BODIES=(
    (0x6dc99d0, 54, 0xd4b8428, '0105020005320160', '564883ec20', 'ea505d0c813660f75da04d95b7b6474cfec1285697c1a8806fe4bce3fec88425'),
    (0x4dfd8c0, 168, 0xd168314, '0105020005320160', '564883ec20', 'f9631ebfbb747952a4ac166b136f37ae8506b6dde4e9cf368f3035ad42a8ebd9'),
    (0x6dc88f0, 63, 0xd4b80dc, '010603000642027001600000', '56574883ec28', '2cff60d119e525f1c5bff99de52e3ff4b8604ea2ffc881de3239835f08903fed'),
    (0x6dc8bb0, 99, 0xd4b81b8, '0104010004420000', '4883ec28ff411c', '6527ad0b1b91ada841e2c0e25da6b0d71cad485c2f6bf3383054f70be33d2718'),
    (0x6dc8310, 127, 0xd4b8090, '010603000642027001600000', '56574883ec28', 'e16f23ec216e5b3258d8655409db9791d9e2a926328b937f2a48a58184197b59'),
    (0x6dc9a10, 128, 0xd4b8430, '0105020005b20160', '564883ec60', 'cfbfc241d18f0261dededd2e363b8971a05592c424f7655e7a031161421a333f'),
    (0x6dc8c20, 103, 0xd4b81c0, '01090500094205300470036002e00000', '41565657534883ec28', '0c45ed914c049cb412a9a155cbe75baab4cfbc25c56cbd20c42cd0be56c401fe'),
    (0x6dca8c0, 137, 0xd4b864c, '010603000662027001600000', '56574883ec38', '0b87a5f9027f2b179e2c8f0c58fa1e3bc06ce9c6e55909fd74c61986c5aea413'),
    (0x6dc93c0, 208, 0xd4b83b0, '010b06000b3207300670056004e002f0', '415741565657534883ec20', '82e89da87b7ddaff4f08d24f45453b17ca618fd7eb4b0b527aabb35510ffb386'),
    (0x6dcadf0, 176, 0xd4b86cc, '010b06000b3207300670056004e002f0', '415741565657534883ec20', 'b6b97932a254415665ce11074972f32690a9fd4c49595ecfc446e02828f4870e'),
    (0x6dc98f0, 209, 0xd4b8418, '010a06000a32063005500470036002e0', '4156565755534883ec20', '10fa7b437f2a0fffdc8fcbbb3c5ac95e1dcd98c4bbe7ec57b1afa958522b2ac6'),
    (0x6dca6d0, 485, 0xd4b8638, '010d07000d4209300870076006c004e002f00000', '4157415641545657534883ec28', '81d10b4c776d1e6e01f0711aaec6e3b14dbbfcff0c1026a04466b8d03b423835'),
    (0x6dc8930, 87, 0xd4b80e8, '010704000732033002700160', '5657534883ec20', 'b170f58e9870ce876cb3afbddac0f0e3c5a58a249d97984184d0f87fc6a10d48'),
)
HELPERS=(
    (0x4dfd870, 59, 'd1375c97eab7e0ec6c807794647df0467d29a4515fcac6121c6eac4fe4e57aa2'),
    (0x6dc9320, 101, 'e159282166bd42aeee865f82fe16f89775fddd330cdb980fd06cc65bd4537d42'),
    (0x6dc8720, 267, '759bb651165afdeb82d932d4f1a8dc7a42e8c66aff8f7099576adcd59c563c28'),
    (0x9eb0950, 1, 'ae3f4619b0413d70d3004b9131c3752153074e45725be13b9a148978895e359e'),
    (0x461d50, 5, '233c14cd9cdd1df1bc090dae445769cf18ebd49be21dce89e72914356e115adb'),
    (0x44aa20, 5, '0c460ef8a5dd790ac342bff045addc6e1eb67e6defc23351e3aa5c949614365b'),
    (0x9e8b840, 1275, 'a58b256f0586986b47e7a37ebb4cebe2b7daf88946548398e07465fb6569f4c9'),
    (0x9e8b480, 382, 'a92cc0e8e8bd36c06030313cadbd87f69eafe346e31539138adc00bbc5a6328a'),
    (0x9e89180, 86, 'bcb94868df7e70cb7adfc746108a54da6b2868c33d8a6e1635ce8197bd3e261e'),
    (0x462000, 10, '4980bd1873eb6ac4d600fcabc7886156595d47cb8d62dc115b4d06d06a234aad'),
    (0x461ff0, 10, '545a0aaf9ba3a2e5346613781c8d85f2ffe03668363d84aad22b29bb6a4c64be'),
)


def validate(read):
    if len(BODIES)!=len(OPS):
        raise ValueError('R89 method count')
    for rva,size,where,uw,code,expected in BODIES:
        body=read(rva,size)
        unwind=bytes.fromhex(uw)
        if (hashlib.sha256(body).hexdigest()!=expected or not body.startswith(bytes.fromhex(code))
                or read(where,len(unwind))!=unwind or unwind[0]!=1 or len(code)//2<max(5,unwind[1])):
            raise RuntimeError(f'Unrecognized R89 list method or unwind data at {rva:#x}')
    for rva,size,expected in HELPERS:
        if hashlib.sha256(read(rva,size)).hexdigest()!=expected:
            raise RuntimeError(f'Unexpected R89 helper at {rva:#x}')


def check(data):
    counts=data['counts']
    if (set(counts)!=set(OPS) or type(data['oracle']) is not bool
            or type(data['windows']) is not int or data['windows']<=0
            or type(data['sequence']) is not int or not 0<data['sequence']<2**64):
        raise ValueError('Invalid R89 audit')
    for row in counts.values():
        if (set(row)!=set(FIELDS) or any(type(v) is not int or not 0<=v<2**64 for v in row.values())
                or row['started']!=row['finished'] or row['nonnull']>row['finished']
                or bool(row['started'])!=bool(row['order'])):
            raise ValueError('R89 incomplete operation')
    return data


class Lists:
    def __init__(self,runtime,game,memo):
        base=verify_native_image(runtime,game)
        w=self.window=runtime.mark_window
        if (runtime.module_paths()['UnityPlayer.dll'] or not memo.events or memo.events.shadow
                or w.diagnostic or any(w.data) or not runtime.static81 or C.sizeof(P)!=8):
            raise RuntimeError('R89 needs the standalone R83 worker in an idle R55 window')
        validate(lambda p,n:C.string_at(base+p,n))
        self.owner=threading.get_ident()
        self.sha=memo.sha
        self.lib=lib=memo.lib
        self.sites=[]
        original=[]
        for name,(rva,_,_,uw,head,_) in zip(OPS,BODIES,strict=True):
            dest=C.cast(getattr(lib,'ba_'+name+'89'),P).value
            site=base+rva
            jump=b'\xe9'+struct.pack('<i',dest-site-5)
            code=bytes.fromhex(head)
            self.sites.append((site,code,jump.ljust(len(code),b'\x90')))
            original.append(entry_trampoline(site,code,bytes.fromhex(uw)))
        vec=(P*len(original))(*original)
        bind=lib.ba_bind89
        bind.argtypes,bind.restype=[P,P,C.POINTER(P),C.c_size_t],C.c_int
        if bind(base,C.addressof(w.data),vec,len(vec))!=1: raise RuntimeError('R89 bind')
        self.trace=getattr(lib,'ba_audit89',None)
        if self.trace:
            self.trace.argtypes,self.trace.restype=[C.POINTER(C.c_uint64),C.c_size_t],C.c_int
            lib.ba_flush89.argtypes,lib.ba_flush89.restype=[],C.c_int
            w.audit89=self
        self.mode=0
        self.select(2)

    def idle(self):
        if threading.get_ident()!=self.owner or any(self.window.data[:2]):
            raise RuntimeError('Active R89 window')
        for i,(site,old,new) in enumerate(self.sites):
            if C.string_at(site,len(old))!=(new if enabled(self.mode,i) else old):
                raise RuntimeError('Unexpected R89 entry')

    def select(self,mode):
        self.idle()
        if mode not in (0,1,2) or (self.trace and mode!=2):
            raise ValueError('Invalid R89 mode')
        if self.mode!=mode:
            for i,(site,old,new) in enumerate(self.sites):
                if enabled(self.mode,i)!=enabled(mode,i):
                    write_code(site,new if enabled(mode,i) else old)
            self.mode=mode
            self.idle()

    def flush(self):
        if not self.lib.ba_flush89(): raise RuntimeError('Active R89 audit at GC')

    def report(self):
        self.idle()
        data=dict(mode=self.mode,sha256=self.sha,diagnostic=bool(self.trace))
        if self.trace:
            n=len(FIELDS)
            buf=(C.c_uint64*(n*len(OPS)+2))()
            oracle=self.trace(buf,len(buf))
            if oracle not in (0,1): raise RuntimeError('R89 identity overflow or incomplete audit')
            rows={k:dict(zip(FIELDS,buf[n*i:n*(i+1)],strict=True)) for i,k in enumerate(OPS)}
            data.update(check(dict(counts=rows,oracle=bool(oracle),sequence=buf[-2],windows=buf[-1])))
            if hasattr(self.lib,'ba_sources89'):
                from observe_lists_r89 import collect
                data['sites']=collect(self.lib.ba_sources89,data)
        return data


def enabled(mode,i):
    return mode==2 or (mode==1 and i<3)
