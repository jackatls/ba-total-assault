"""Read one plain-data checkpoint without creating disposable native GC handles.

The persistent runtime and controller are never modified. Only the observation
object sees this reader. Its lifetime ends before normal collection resumes.
"""
import copy
import ctypes as C


class BorrowedCheckpoint:
    def __init__(self, obs, deferred):
        self.obs = obs
        self.runtime = r = obs.r
        self.deferred = deferred
        self.disabled = r.api('gc_is_disabled', C.c_bool)
        self.disable = r.api('gc_disable', None)
        self.enable = r.api('gc_enable', None)
        self.reader = copy.copy(r)
        self.reader.keep = self.borrow
        self.count = self.calls = 0
        self.active = False

    def borrow(self, obj):
        if not self.active:
            raise RuntimeError('Native value outlived its checkpoint scope')
        if obj:
            self.count += 1
        return obj

    def state(self, wrapper, battle):
        if self.obs.r is not self.runtime or self.active:
            raise RuntimeError('Nested or stale observation')
        if self.disabled() != self.deferred:
            raise RuntimeError('Unexpected native GC state before checkpoint')
        if not self.deferred:
            self.disable()
        try:
            if not self.disabled():
                raise RuntimeError('Native collector was not paused')
            self.active = True
            self.obs.r = self.reader
            value = self.obs.state(wrapper, battle)
            if not self.disabled():
                raise RuntimeError('Collector state changed inside checkpoint')
            self.calls += 1
            return value
        finally:
            self.obs.r = self.runtime
            self.active = False
            if not self.deferred:
                self.enable()

    def report(self):
        return dict(checkpoints=self.calls, borrowed=self.count, deferred=self.deferred)
