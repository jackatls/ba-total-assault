"""Short-lived borrowed reads for the offline controller.

Use a separate instance of the R49 compiled reader. The runtime, handle
owner, mutation calls and checkpoint reader keep their original identities.
Only plain Python values may survive the pre-Update control block.
"""
import weakref


class ControlReads:
    def __init__(self, checkpoint, state_name):
        self.obs = checkpoint.obs
        self.runtime = checkpoint.runtime
        self.deferred = checkpoint.deferred
        self.disabled, self.disable, self.enable = checkpoint.disabled, checkpoint.disable, checkpoint.enable
        self.active = False
        self.windows = self.regular = self.getters = 0
        self.state_name = state_name
        self.sha256 = checkpoint.sha256
        self.original = self.obs.call
        self.bridge = type(checkpoint.bridge)(weakref.proxy(self))
        self.methods = {name:getattr(self.bridge, name)
                        for name in ('scalar', 'field', 'items', 'skill_use', 'props')}

    def call(self, obj, name, args=()):
        if not self.active:
            raise RuntimeError('R60 read outside the controller')
        if ((name == self.state_name or name == 'GetBaseCost' or name.startswith('get_'))
                and (not args or (len(args) == 1 and type(args[0]) is int))):
            self.getters += 1
            return self.bridge.call(obj, name, args)
        # In particular, never route Add/ReceiveInput, selection setters,
        # multi-argument methods or a nullable target array through R49.
        self.regular += 1
        return self.original(obj, name, args)

    def __enter__(self):
        attrs = vars(self.obs)
        if (self.active or self.obs.r is not self.runtime or 'call' in attrs
                or self.methods.keys() & attrs.keys()):
            raise RuntimeError('Nested R60 scope or modified observation')
        if self.disabled() != self.deferred:
            raise RuntimeError('Unexpected GC status before R60 scope')
        if not self.deferred:
            self.disable()
        try:
            if not self.disabled():
                raise RuntimeError('R60 requires paused GC')
            attrs.update(self.methods)
            attrs['call'] = self.call
            self.active = True
            self.windows += 1
        except BaseException:
            self._release()
            raise
        return self

    def _release(self):
        self.active = False
        attrs = vars(self.obs)
        attrs.pop('call', None)
        for key in self.methods:
            attrs.pop(key, None)
        if not self.deferred:
            self.enable()

    def __exit__(self, *exc):
        try:
            if not self.disabled():
                raise RuntimeError('GC resumed inside R60 scope')
        finally:
            self._release()

    def report(self):
        if self.active:
            raise RuntimeError('R60 scope still open')
        return dict(sha256=self.sha256, windows=self.windows, reads=self.bridge.reads,
                    getters=self.getters, regular=self.regular, deferred=self.deferred)


def check_report(value, checkpoint, batches):
    if (not checkpoint or not value or value.get('sha256') != checkpoint['compiled']['sha256']
            or value.get('deferred') != checkpoint['deferred']
            or not batches <= value['windows'] <= batches+1
            or not value['reads'] >= value['windows'] or value['getters'] < value['windows']
            or value['regular'] < 0):
        raise ValueError('Missing R60 control reads or inconsistent scope')
    return value
