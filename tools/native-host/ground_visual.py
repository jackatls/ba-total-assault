"""Experimental logical side-effect adapter for a native visual callback.

No Boss/frame/direction constants: original Execute chooses the command's
characters and targetPoint, then invokes its VisualizeDelegate at native timing.
This ports only the direction write observed in ForceMoveToGroundPointVisual.
Other visual callbacks and asynchronous actor availability remain unverified.
"""
import ctypes as C
import json

P = C.c_void_p
FORCE_MOVE = 'GroundCommandForceMoveToGroundPoint'


class GroundVisualDirections:
    def __init__(self, observation, battle, log_path):
        self.o, self.r, self.battle = observation, observation.r, battle
        self.log_path = log_path
        self.bindings, self.errors, self.calls, self.writes = [], [], 0, 0
        self.targets, self.validating, self.validations = {}, False, 0
        self.command_types = {}
        self.callback = C.CFUNCTYPE(None, P, P, P)(self._receive)
        ground = self.o.call(battle, 'get_Ground')
        stage = self.o.call(ground, 'get_Stage')
        if not stage:
            raise RuntimeError('Ground visual adapter requires initialized stage')
        self.stage = stage
        global_ = self.o.field(stage, 'Global')
        events = list(self.o.items(self.o.field(global_, 'GroundEvents'))) if global_ else []
        for section in self.o.items(self.o.field(stage, 'Sections')):
            events.extend(self.o.items(self.o.field(section, 'EventList')))
        commands = {}
        for event in events:
            for command in self.o.items(self.o.field(event, 'Commands')):
                commands[command] = command
        for command in commands:
            klass = self.r.object_class(command)
            name = self.r.api('class_get_name', C.c_char_p, P)(klass).decode()
            self.command_types[name] = self.command_types.get(name, 0) + 1
            if name != FORCE_MOVE:
                continue
            definition = self.r.field(klass, b'VisualizeDelegate')
            if not definition or self.o.field(command, 'VisualizeDelegate'):
                raise RuntimeError('Cannot replace an existing ground visual delegate')
            type_ = self.r.api('field_get_type', P, P)(definition)
            action_class = self.r.api('class_from_type', P, P)(type_)
            self.r.api('runtime_class_init', None, P)(action_class)
            action = self.r.keep(self.r.object_new(action_class))
            # IL2CPP delegates require a real MethodInfo. A raw ctypes address
            # alone is not a registered managed method and is not sufficient.
            visual_class = self.r.resolve('GroundCommandForceMoveToGroundPointVisual, BlueArchive')
            visual = self.r.keep(self.r.object_new(visual_class))
            visual_method = self.r.method(visual_class, b'Visualize', 1)
            if not visual_method or not P.from_address(visual_method).value:
                raise RuntimeError('Original ground visual method metadata missing')
            original = P(P.from_address(visual_method).value)
            self.r.call(action_class, '.ctor', action, [visual, C.addressof(original)])
            function = P(C.cast(self.callback, P).value)
            for name in (b'method_ptr', b'invoke_impl'):
                slot = self.r.field(action_class, name)
                if not slot:
                    raise RuntimeError('Native delegate dispatch field missing')
                self.r.field_set(action, slot, C.addressof(function))
            self.targets[visual] = command
            self.validating = True
            previous_validations = self.validations
            self.r.call(action_class, 'Invoke', action, [battle])
            self.validating = False
            self.check()
            if self.validations != previous_validations + 1:
                raise RuntimeError('Native ground delegate invocation not observed')
            self.r.field_set_object(command, definition, action)
            if self.o.field(command, 'VisualizeDelegate') != action:
                raise RuntimeError('Ground visual delegate readback mismatch')
            self.bindings.append((command, definition, action))
        if not commands:
            raise RuntimeError('Ground stage command inventory is empty')
        # A valid stage can contain no ForceMoveToGroundPoint commands. There
        # is nothing for this specific adapter to bind; that does not verify
        # other visual side effects. Keep reporting the full command inventory.

    def _receive(self, visual, battle, method):
        # Never unwind Python exceptions through a native delegate invocation.
        try:
            command = self.targets.get(visual)
            if command is None or battle != self.battle:
                raise RuntimeError('Ground visual delegate argument identity mismatch')
            if self.validating:
                self.validations += 1
                return
            self.calls += 1
            if self.calls > 10000:
                raise RuntimeError('Ground visual callback budget exceeded')
            instant = self.o.scalar(self.o.field(command, 'IsInstantMove'))
            target = self.o.field(command, 'targetPoint')
            record = {'frame': self.o.scalar(self.o.call(battle, 'get_CurrentFrame')),
                      'commandType': FORCE_MOVE, 'instantMove': instant,
                      'targetPresent': bool(target), 'writes': []}
            # The original visual method gates on IsInstantMove and targetPoint;
            # it does NOT test UseGroundPointDirection at this call site.
            if instant and target:
                direction = self.o.field(target, 'Direction')
                characters = self.o.field(command, 'charactersToApplyList')
                if not characters:
                    raise RuntimeError('Native force-move selected character list missing')
                for character in self.o.items(characters):
                    if not character:
                        raise RuntimeError('Native force-move selected character missing')
                    before = self.o.scalar(self.o.call(character, 'get_Direction'))
                    self.o.call(character, 'set_Direction', [self.r.unbox(direction)])
                    record['writes'].append({'entityId': self.o.scalar(self.o.call(character, 'get_EntityId')),
                                             'input': self.o.scalar(direction), 'before': before,
                                             'after': self.o.scalar(self.o.call(character, 'get_Direction'))})
                    self.writes += 1
            with self.log_path.open('a', encoding='utf8') as log:
                log.write(json.dumps(record) + '\n')
        except Exception as error:
            self.errors.append(str(error))

    def check(self):
        if self.errors:
            raise RuntimeError('Ground visual callback failed: ' + self.errors[0])
        if self.o.call(self.o.call(self.battle, 'get_Ground'), 'get_Stage') != self.stage:
            raise RuntimeError('Ground stage replaced; visual callback rebinding is not implemented')

    def close(self):
        self.check()
        for command, definition, action in self.bindings:
            if self.o.field(command, 'VisualizeDelegate') != action:
                raise RuntimeError('Ground visual delegate changed during battle')
            self.r.field_set_object(command, definition, None)

    def report(self):
        return {'enabled': True, 'applicable': bool(self.bindings), 'mode': 'ground-force-move-direction-adapter',
                'nativeSetterUsed': self.writes > 0, 'originalVisualMethodReused': False,
                'boundCommands': len(self.bindings), 'commandTypes': self.command_types,
                'delegateInvocationChecks': self.validations,
                'calls': self.calls, 'writes': self.writes, 'errors': self.errors,
                'allVisualSideEffectsVerified': False, 'asyncActorAvailabilityModeled': False}
