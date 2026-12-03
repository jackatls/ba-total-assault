"""Read managed effect graphs, matching effects.js without executing collections.

Entity/group/battle and versioned definition references are explicit boundaries.
Unsupported native state, delegates, or collections fail rather than disappear.
"""
import ctypes as C
import re

P = C.c_void_p


class EffectReader:
    def __init__(self, observation):
        self.o, self.r = observation, observation.r
        self.field_cache = {}

    def classname(self, klass):
        return self.r.api('class_get_namespace', C.c_char_p, P)(klass).decode() + '.' + self.r.api('class_get_name', C.c_char_p, P)(klass).decode()

    def fields(self, klass):
        if klass not in self.field_cache:
            fields, cursor = [], klass
            while cursor:
                iterator = P()
                while field := self.r.api('class_get_fields', P, P, C.POINTER(P))(cursor, C.byref(iterator)):
                    if not self.r.api('field_get_flags', C.c_int, P)(field) & 16:
                        fields.append((field, self.r.api('field_get_name', C.c_char_p, P)(field).decode()))
                cursor = self.r.api('class_get_parent', P, P)(cursor)
            self.field_cache[klass] = fields
        return self.field_cache[klass]

    def derives(self, klass, name):
        while klass:
            if self.classname(klass) == name:
                return True
            klass = self.r.api('class_get_parent', P, P)(klass)
        return False

    def array(self, obj, index):
        klass = self.r.object_class(obj)
        element = self.r.element_class(klass)
        length = self.r.api('array_length', C.c_size_t, P)(obj)
        if not 0 <= index < length:
            raise RuntimeError('Effect array index out of bounds')
        address = obj + 32 + index * self.r.element_size(klass)
        if self.r.is_value(element):
            return self.r.keep(self.r.api('value_box', P, P, P)(element, address))
        return self.r.keep(P.from_address(address).value)

    def collection(self, obj):
        o = self.o
        klass = self.r.object_class(obj)
        has = lambda name: bool(self.r.field(klass, name.encode()))
        def count(name):
            result = o.scalar(o.field(obj, name))
            if type(result) is not int or not 0 <= result <= 100000:
                raise RuntimeError('Effect collection limit')
            return result
        def indexed(values):
            return [dict(index=i, value=value) for i, value in enumerate(values)]
        if self.classname(klass).endswith('[]'):
            size = self.r.api('array_length', C.c_size_t, P)(obj)
            if size > 100000:
                raise RuntimeError('Effect array limit')
            return 'array', indexed([self.array(obj, i) for i in range(size)])
        if has('_dictionary'):
            return self.collection(o.field(obj, '_dictionary'))
        if has('_items'):
            return 'list', indexed([self.array(o.field(obj, '_items'), i) for i in range(count('_size'))])
        if has('items'):
            return self.collection(o.field(obj, 'items'))
        if has('_entries'):
            result, entries = [], o.field(obj, '_entries')
            for i in range(count('_count')):
                entry = self.array(entries, i)
                if o.scalar(o.field(entry, 'hashCode')) >= 0:
                    result.append(dict(key=o.field(entry, 'key'), value=o.field(entry, 'value')))
            return 'dictionary', result
        if has('_slots'):
            result, slots = [], o.field(obj, '_slots')
            for i in range(count('_lastIndex')):
                entry = self.array(slots, i)
                if o.scalar(o.field(entry, 'hashCode')) >= 0:
                    result.append(o.field(entry, 'value'))
            return 'set', indexed(result)
        if has('_array') and has('_head') and has('_size'):
            array, head, size = o.field(obj, '_array'), count('_head'), count('_size')
            capacity = self.r.api('array_length', C.c_size_t, P)(array)
            return 'queue', indexed([self.array(array, (head + i) % capacity) for i in range(size)])
        if has('_set') or has('root'):
            source = o.field(obj, '_set') if has('_set') else obj
            node, stack, seen, result = o.field(source, 'root'), [], set(), []
            size = o.scalar(o.field(source, 'count'))
            if type(size) is not int or not 0 <= size <= 100000:
                raise RuntimeError('Effect sorted collection limit')
            while node or stack:
                while node:
                    if node in seen or len(seen) > size:
                        raise RuntimeError('Invalid sorted effect collection')
                    seen.add(node)
                    stack.append(node)
                    node = o.field(node, '<Left>k__BackingField')
                node = stack.pop()
                item = o.field(node, '<Item>k__BackingField')
                result.append(dict(key=o.field(item, 'key'), value=o.field(item, 'value')) if has('_set') else dict(index=len(result), value=item))
                node = o.field(node, '<Right>k__BackingField')
            if len(result) != size:
                raise RuntimeError('Effect sorted collection count mismatch')
            return ('sortedDictionary' if has('_set') else 'sortedSet'), result
        return None

    def graph(self, root, max_nodes=4000, max_items=2000, max_depth=32):
        nodes, seen, definitions = [], {}, []
        o = self.o
        def primitive(obj, extended=False):
            if not obj:
                return True, None
            klass = self.r.object_class(obj)
            name = self.classname(klass)
            scalar_types = {'System.String', 'System.Boolean', 'System.Int32', 'System.UInt32', 'System.Int64', 'System.UInt64', 'System.Single', 'System.Double', 'System.Byte', 'System.SByte', 'System.Int16', 'System.UInt16'}
            if extended:
                scalar_types.update({'UnityEngine.Vector2', 'UnityEngine.Vector3', 'MX.Logic.BattleEntities.EntityId', 'MX.Core.Math.BasisPoint'})
            return (True, o.scalar(obj)) if name in scalar_types or self.r.api('class_is_enum', C.c_bool, P)(klass) else (False, None)
        def field_value(field, obj):
            return self.r.keep(self.r.api('field_get_value_object', P, P, P)(field, obj))
        def visit(obj, path, depth):
            is_scalar, value = primitive(obj, True)
            if is_scalar:
                return value
            klass, name = self.r.object_class(obj), o.typename(obj)
            if name in ('System.IntPtr', 'System.UIntPtr'):
                raise RuntimeError('Native state in effect graph: ' + str(path))
            if depth > 0:
                if self.derives(klass, 'MX.Logic.BattleEntities.Entity'):
                    return {'$entity': o.props(obj, ['EntityId']), 'type': name}
                if self.derives(klass, 'MX.Logic.Battles.Battle'):
                    return {'$battle': True, 'type': name}
                if self.derives(klass, 'MX.Logic.Battles.CharacterGroup'):
                    return {'$group': o.props(obj, ['GroupTag', 'GroupId']), 'type': name}
            if name.startswith(('MX.Data.', 'MX.Logic.Data.', 'MX.GameData.DAO.')) or name.endswith('Excel') or name == 'System.RuntimeType':
                identity = {}
                for field, label in self.fields(klass):
                    is_scalar, value = primitive(field_value(field, obj))
                    if is_scalar and value is not None:
                        identity[label] = value
                reference = dict(type=name, identity=identity)
                definitions.append(dict(path=path, **reference))
                return {'$definition': reference}
            if obj in seen:
                return {'$ref': seen[obj]}
            if len(nodes) >= max_nodes or depth > max_depth:
                raise RuntimeError('Effect graph observation limit: ' + str(path))
            node = dict(id='n' + str(len(nodes)), type=name, fields={})
            seen[obj] = node['id']
            nodes.append(node)
            if self.derives(klass, 'System.Delegate'):
                node['method'] = o.scalar(o.call(o.call(obj, 'get_Method'), 'ToString'))
                node['target'] = visit(o.call(obj, 'get_Target'), path + ['$target'], depth + 1)
            elif mapped := self.collection(obj):
                kind, entries = mapped
                if len(entries) > max_items:
                    raise RuntimeError('Effect collection item limit')
                node.update(collection=kind, count=len(entries), entries=[])
                for i, entry in enumerate(entries):
                    row = {'key': visit(entry['key'], path + [i, 'key'], depth + 1)} if 'key' in entry else {'index': i}
                    row['value'] = visit(entry['value'], path + [i, 'value'], depth + 1)
                    node['entries'].append(row)
            else:
                for field, label in self.fields(klass):
                    node['fields'][label] = {'excluded': 'credential'} if re.search('secret|password|token|credential|ticket', label, re.I) else visit(field_value(field, obj), path + [label], depth + 1)
            return {'$ref': node['id']}
        value = visit(root, [], 0)
        return dict(root=value, nodes=nodes, coverage=dict(complete=True, scope='reachable managed fields; game definitions are references', gaps=[], definitions=definitions))
