"""Checked, opt-in typed template queries for the independent offline worker."""
import ctypes as C
import hashlib
from native_update import P, entry_trampoline, jump, write_code, verify_native_image, sha256

GROUPS=('stat','dot','status','immune')
TYPES=('O249a22a2b26edcb4887a986bebdc2a0042bf42d40934837961b4f2f1ad2025f8',
       'DotProcessor','StatusProcessor','ImmuneProcessor')
EFFECTS=('MX.Logic.Skills.LogicEffects.StatChangeEffect', 'MX.Logic.BattleEntities.DotAbility',
         'MX.Logic.BattleEntities.StatusResult', 'MX.Logic.Skills.LogicEffects.ImmuneEffect')
HASH='MX.Core.Services.Hash64'
SITES=(
    (0x13040e0,0xcd376cc,'6af2c09551a16cc07f3d3038c73efdf3978ae276ce658275e4ed28ab6b28cb76'),
    (0x12f5010,0xcd357b0,'021336a609a0302dfb4965b7f5ea1f81b752a89fb7cc954ee58832d9dac659e5'),
    (0x1315b30,0xcd38d28,'6b304c3073eca05c824af9d9b2c73669530c70a805334b9e973189b748e45557'),
    (0x1306ba0,0xcd37c30,'d0d02b9dc7ea8d4b1dc7739f720afaa1c1512d4926d4d6c7c2d14505868eee68'))
PROLOGUE=bytes.fromhex('41565657534883ec284489c34889d74889ce')
UNWIND=bytes.fromhex('01090500094205300470036002e00000')
FIELDS=('bypass','checked','hit','empty','visited','excluded','miss','wrong')


def field_at(r, klass, offset, expected=None, name=None):
    api=r.api
    it=P()
    while f:=api('class_get_fields',P,P,P)(klass,C.byref(it)):
        if api('field_get_offset',C.c_size_t,P)(f)!=offset:
            continue
        if name and api('field_get_name',C.c_char_p,P)(f).decode()!=name:
            raise RuntimeError('R52 holder field name changed')
        t=api('field_get_type',P,P)(f)
        if expected:
            text=api('type_get_name',P,P)(t)
            try:
                if C.string_at(text).decode()!=expected:
                    raise RuntimeError('R52 field type changed')
            finally:
                api('free',None,P)(text)
        return f,api('class_from_type',P,P)(t)
    raise RuntimeError('R52 field missing')


def check_layout(r):
    classes=[]
    for group,processor,element in zip(GROUPS,TYPES,EFFECTS,strict=True):
        k=r.resolve('MX.Logic.BattleEntities.'+processor+', BlueArchive')
        collection=f'System.Collections.Generic.List<MX.Logic.BattleEntities.ExpirableObjectHolder<{element}>>'
        f,lst=field_at(r,k,56 if group=='stat' else 16,collection)
        array=field_at(r,lst,16)[1]
        holder=r.api('class_get_element_class',P,P)(array)
        _,value=field_at(r,holder,16,element,'<Value>k__BackingField')
        field_at(r,holder,152 if group=='status' else 32,'System.Boolean','<IsExpired>k__BackingField')
        classes.append((k,f,lst,holder,value))
    field_at(r,classes[2][-1],80,HASH)
    field_at(r,classes[1][-1],64,f'System.Collections.Generic.HashSet<{HASH}>')
    field_at(r,r.resolve('MX.Logic.Skills.LogicEffects.LogicEffect, BlueArchive'),120,HASH)
    return classes


class TemplateQueries:
    def __init__(self,r,game,library):
        base=verify_native_image(r,game)
        if r.module_paths()['UnityPlayer.dll']:
            raise RuntimeError('Offline worker required')
        check_layout(r)
        for site,uw,expected in SITES:
            code=C.string_at(base+site,173)
            if (not code.startswith(PROLOGUE) or hashlib.sha256(code).hexdigest()!=expected
                    or C.string_at(base+uw,len(UNWIND))!=UNWIND):
                raise RuntimeError('Unrecognized template method or unwind metadata')
        if (hashlib.sha256(C.string_at(base+0x13960f0,76)).hexdigest()!=
                '3661b76a8aee2631a00c88d33002b7750a31597070853cec1810f979b6285a7e'
                or C.string_at(base+0x11bdf90,7)!=bytes.fromhex('4839d10f94c0c3')):
            raise RuntimeError('Changed template predicate')
        path=library.resolve(strict=True)
        self.sha=sha256(path)
        lib=self.lib=C.CDLL(str(path))
        targets=[C.cast(getattr(lib,'ba_template_'+k+'52'),P).value for k in GROUPS]
        self.snapshot=getattr(lib,'ba_templates_check52',None)
        if self.snapshot:
            self.snapshot.argtypes,self.snapshot.restype=[C.POINTER(C.c_uint64)],None
        defaults=(P*4)(*(entry_trampoline(base+s,PROLOGUE,UNWIND) for s,_,_ in SITES))
        bind=lib.ba_bind_templates52
        bind.argtypes,bind.restype=[C.POINTER(P),P],C.c_int
        if not bind(defaults,base+0x13960f0):
            raise RuntimeError('Template helper already bound')
        for (site,_,_),target in zip(SITES,targets,strict=True):
            write_code(base+site,jump(target).ljust(len(PROLOGUE),b'\x90'))

    def report(self):
        report=dict(sha256=self.sha,shadow=bool(self.snapshot))
        if self.snapshot:
            values=(C.c_uint64*(len(GROUPS)*len(FIELDS)))()
            self.snapshot(values)
            rows={key:dict(zip(FIELDS,values[i*len(FIELDS):(i+1)*len(FIELDS)],strict=True))
                  for i,key in enumerate(GROUPS)}
            if any(v['wrong'] or v['checked']!=v['hit']+v['miss'] for v in rows.values()):
                raise RuntimeError('R52 template disagreement: '+str(rows))
            report['queries']=rows
        return report
