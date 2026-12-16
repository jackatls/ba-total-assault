"""Restrict the R83 type-name digest to one checked offline x64 call site."""
import ctypes as C
import hashlib
import threading

from native_update import P, write_code

SITE=0x1418302
GETTER=0x9eafa90
DIGEST=0x11bdbb0
BLOCK=bytes.fromhex('4c8b00498b90100200004889c141ff90080200004889c131d2e89058daff')
BODIES=(
    (0x1418100,729,'d54d1c1918b5af78b7f1112cfc0b5182827425b69b3c2fc3d7e5766f879fb4c7'),
    (DIGEST,199,'161464273082af507eb9e3b2bf3c1a0a24ffd032f35ff5f88f30b8f56aebbcef'),
    (0x3c6ab0,182,'ac20d9eea54997ba6a7cff9df4155b376158a603bb6e943ef9fcddef09b084da'),
)
FIELDS=('calls','hits','fills','bypass','checked','mismatches','trace')


def validate(read):
    if read(GETTER,5)!=bytes.fromhex('e91b7051f6') or read(SITE,len(BLOCK))!=BLOCK:
        raise ValueError('Unexpected R83 getter or event call site')
    for addr,size,expected in BODIES:
        if hashlib.sha256(read(addr,size)).hexdigest()!=expected:
            raise ValueError('Unexpected R83 method body')


def replacement(target):
    # rcx = System.Type returned by GetType, rdx = effect->klass. Existing
    # constructor supplies the call frame, stack alignment and shadow space.
    body=bytes.fromhex('4889c1488b1748b8')+target.to_bytes(8,'little')+b'\xff\xd0'
    return body.ljust(len(BLOCK),b'\x90')


def check(values):
    if set(values)!=set(FIELDS)|{'mode','shadow'} or values['mode'] not in ('classic','full'):
        raise ValueError('Missing digest measurements')
    if any(type(values[k])!=int or not 0<=values[k]<2**64 for k in FIELDS):
        raise ValueError('Bad digest counters')
    if (values['calls']!=values['hits']+values['fills']+values['bypass']
            or values['checked']!=(values['hits'] if values['shadow'] else 0)
            or values['mismatches'] or (values['hits'] and not values['fills'])
            or (values['mode']=='classic' and any(values[k] for k in FIELDS))):
        raise ValueError('Inconsistent event digest or disagreement')
    return values


class EventDigests:
    def __init__(self,base,lib):
        validate(lambda p,n:C.string_at(base+p,n))
        self.addr=base+SITE
        self.owner=threading.get_ident()
        self.lib=lib
        self.active=False
        self.mode='classic'
        self.code={'classic':BLOCK,'full':replacement(C.cast(lib.ba_event_digest83,P).value)}
        lib.ba_digest_bind83.argtypes=[P,P]
        lib.ba_digest_begin83.argtypes=[]
        lib.ba_digest_end83.argtypes=[C.POINTER(C.c_uint64)]
        mode=lib.ba_digest_bind83(base+GETTER,base+DIGEST)
        if mode not in (0,1): raise RuntimeError('Cannot bind event digest')
        self.shadow=bool(mode)
        self.select('full')

    def idle(self):
        if (self.active or threading.get_ident()!=self.owner or
                C.string_at(self.addr,len(BLOCK))!=self.code[self.mode]):
            raise RuntimeError('Unexpected or active event digest worker')

    def select(self,mode):
        self.idle()
        if self.mode!=mode:
            write_code(self.addr,self.code[mode])
            self.mode=mode
            self.idle()

    def begin(self):
        self.idle()
        if not self.lib.ba_digest_begin83(): raise RuntimeError('Overlapping digest windows')
        self.active=True

    def end(self):
        buf=(C.c_uint64*len(FIELDS))()
        if not self.active or threading.get_ident()!=self.owner or not self.lib.ba_digest_end83(buf):
            raise RuntimeError('Unbalanced digest windows')
        self.active=False
        self.idle()
        return check(dict(zip(FIELDS,buf),mode=self.mode,shadow=self.shadow))
