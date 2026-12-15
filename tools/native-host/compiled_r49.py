"""An optional compiled checkpoint, never used by the controller or the battle."""
import hashlib
from importlib.machinery import ExtensionFileLoader
from importlib.util import module_from_spec, spec_from_loader
from functools import lru_cache
import weakref
from borrow_r46 import BorrowedCheckpoint


@lru_cache(maxsize=1)
def load_reader(path, digest):
    if path.suffix.lower() != '.dll' or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError('Expected the pinned CPython extension')
    loader = ExtensionFileLoader('checkpoint49', str(path))
    spec = spec_from_loader(loader.name, loader)
    mod = module_from_spec(spec)
    loader.exec_module(mod)
    return mod.Reader


class CompiledCheckpoint(BorrowedCheckpoint):
    def __init__(self, obs, deferred, library):
        super().__init__(obs, deferred)
        path = library.resolve(strict=True)
        self.sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        self.bridge = load_reader(path, self.sha256)(weakref.proxy(self))
        self.methods = {k:getattr(self.bridge, k)
                        for k in ('field', 'call', 'scalar', 'props', 'items', 'skill_use')}

    def state(self, wrapper, battle):
        attrs = vars(self.obs)
        if self.active or self.methods.keys() & attrs.keys():
            raise RuntimeError('Unexpected checkpoint overrides')
        try:
            attrs.update(self.methods)
            return super().state(wrapper, battle)
        finally:
            for k in self.methods:
                attrs.pop(k, None)

    def report(self):
        report = super().report()
        report['borrowed'] += self.bridge.reads
        report['compiled'] = dict(sha256=self.sha256, reads=self.bridge.reads)
        return report
