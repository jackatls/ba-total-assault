"""Count managed allocations in our native batches, separate from latency runs."""
import ctypes as C
import hashlib
import json
import re
from pathlib import Path

from native_update import verify_native_image
P=C.c_void_p


class Row(C.Structure):
    _fields_=[('klass',P),('objects',C.c_uint64),('size',C.c_uint64)]


class AllocationProbe:
    def __init__(self,runtime,game):
        verify_native_image(runtime,game)
        api=runtime.api
        self.dll=dll=C.CDLL(str(Path(__file__).with_name('alloc.dll')))
        self.runtime=runtime
        self.size=api('object_get_size',C.c_uint32,P)
        self.events=api('profiler_set_events',None,C.c_int)
        self.class_type=api('class_get_type',P,P)
        self.type_name=api('type_get_name',P,P)
        self.free=api('free',None,P)
        dll.ba_alloc_begin.argtypes,dll.ba_alloc_begin.restype=[P],None
        dll.ba_alloc_read.argtypes,dll.ba_alloc_read.restype=[C.POINTER(Row)],C.c_uint
        dll.ba_alloc_watch.argtypes,dll.ba_alloc_watch.restype=[C.c_int],None
        api('profiler_install',None,P,P)(None,C.cast(dll.ba_alloc_shutdown,P))
        api('profiler_install_allocation',None,P)(C.cast(dll.ba_alloc_event,P))

    def begin(self):
        if getattr(self.dll,'ba_paths_begin',None):
            self.iteration=getattr(self,'iteration',0)+1
            self.dll.ba_paths_begin.argtypes,self.dll.ba_paths_begin.restype=[C.c_uint32,P],None
            self.dll.ba_paths_begin(0x48711603+self.iteration,self.runtime.dll._handle)
        self.frame_set=getattr(self.dll,'ba_frame56',None)
        if self.frame_set:
            self.frame_set.argtypes,self.frame_set.restype=[C.c_uint],None
            self.frames=0
        self.dll.ba_alloc_begin(C.cast(self.size,P))
        self.events(0x80)

    def advance(self,batch,n):
        self.dll.ba_alloc_watch(1)
        try:
            if not self.frame_set:
                return batch.advance(n)
            # Keep the original outer observation, control and GC boundaries.
            # Split only the profiler's call into individual native updates.
            if n<1: raise ValueError('Empty diagnostic batch')
            completed=0
            for _ in range(n):
                self.frame_set(self.frames+1)
                result=batch.advance(1)
                if result.advanced!=1 or result.finished:
                    raise ValueError('Frame census requires the full fixed replay')
                self.frames+=1
                completed+=1
            result.advanced=completed
            return result
        finally:
            self.dll.ba_alloc_watch(0)

    def finish(self,output):
        self.events(0)
        table=(Row*8192)()
        if self.dll.ba_alloc_read(table):
            raise ValueError('Allocation profiler overflow or unknown objects')
        records=[]
        labels={}
        for row in table:
            if not row.klass:continue
            text=self.type_name(self.class_type(row.klass))
            try:
                full=C.string_at(text).decode('utf8')
            finally:
                self.free(text)
            tag=hashlib.sha256(full.encode()).hexdigest()[:16]
            label=re.sub(r'O[0-9a-f]{50,}', '?', full)[:200]
            labels[row.klass]=tag
            records.append(dict(tag=tag,label=label,count=row.objects,bytes=row.size))
        if self.frame_set:
            import gzip
            slots={i:labels[r.klass] for i,r in enumerate(table) if r.klass}
            if len(slots)!=len(set(slots.values())):
                raise ValueError('Ambiguous class tag')
            ptr=P()
            self.dll.ba_read56.argtypes,self.dll.ba_read56.restype=[C.POINTER(P)],C.c_uint
            count=self.dll.ba_read56(C.byref(ptr))
            if count!=sum(r.objects for r in table) or self.frames!=7200:
                raise ValueError('Incomplete frame census')
            (output/'frames56.json').write_text(json.dumps(dict(frames=self.frames,slots=slots)),'utf8')
            with gzip.open(output/'events56.bin.gz','wb',compresslevel=1) as stream:
                stream.write(C.string_at(ptr,count*8))
        if getattr(self.dll,'ba_paths_read',None):
            class Sample(C.Structure):
                _fields_=[('klass',P),('frames',C.c_uint32*48)]
            ptr=C.POINTER(Sample)()
            self.dll.ba_paths_read.argtypes=[C.POINTER(C.POINTER(Sample))]
            self.dll.ba_paths_read.restype=C.c_uint32
            count=self.dll.ba_paths_read(C.byref(ptr))
            entries=[]
            for i in range(count):
                frames=[]
                for f in ptr[i].frames:
                    if not f:break
                    frames.append(hex(f))
                entries.append([labels[ptr[i].klass],frames])
            (output/'allocation-paths.json').write_text(json.dumps(entries),'utf8')
        if not records:raise ValueError('Empty allocation trace')
        records.sort(key=lambda r:(-r['count'],r['tag']))
        (output/'allocation.json').write_text(json.dumps(records,indent=1),'utf-8')
