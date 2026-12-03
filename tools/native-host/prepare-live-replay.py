"""Derive a local-only replay from complete real UI recording, without guessing inputs."""
import argparse
import hashlib
import json
from pathlib import Path

from native_input import validate_native_input
from native_controls import NativeControls


def read(path):
    return json.loads(path.read_bytes())


def prepare(recording, output):
    if output.exists():
        raise ValueError('Replay output must be a new directory')
    if (recording / 'failure.json').exists():
        raise ValueError('Failed recording cannot be replayed as a complete reference')
    complete = read(recording / 'complete.json')
    if not complete['sceneConfirmed']:
        raise ValueError('Real scene membership not confirmed')
    records = [json.loads(line) for line in (recording / 'events.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    initialized = [e['data'] for e in records if e['kind'] == 'initialized']
    if len(initialized) != 1:
        raise ValueError('Exactly one original initialization required')
    events = [e for e in records if e['kind'] in ('input', 'control')]
    if any(type(e['data'].get('sequence')) is not int for e in events):
        raise ValueError('Recording predates native control sequencing; cannot infer missing calls')
    events.sort(key=lambda e: e['data']['sequence'])
    if [e['data']['sequence'] for e in events] != list(range(len(events))):
        raise ValueError('Missing or duplicate external event sequence')
    steps, controls = [], []
    for event in events:
        data = event['data']
        if data['insideBattleUpdate']:
            raise ValueError('Calls inside Battle.Update cannot be moved between frames')
        if event['kind'] == 'input':
            if len(data['inputInfos']) != 1:
                raise ValueError('Multi-stage input replay unsupported')
            value = data['inputInfos'][0]
            validate_native_input(value)
            frame = data['clock']['logicFrame']
            steps.append(dict(atFrame=frame, latestFrame=frame + 10, sequence=data['sequence'],
                              card=dict(characterId=data['card']['CharacterId']), nativeInput=value))
        else:
            controls.append(dict(atFrame=data['logicFrame'], **{k: data[k] for k in ('sequence', 'method', 'value', 'before', 'after')}))
    if len(steps) != complete['inputs']:
        raise ValueError('Input count differs from completed recording')
    plan = dict(schemaVersion=1, stageId=initialized[0]['setting']['StageId'], requireWin=False, steps=steps, controls=controls)
    NativeControls(None, None, plan, None)  # Validate ordering before creating output.
    fixture = read(recording / 'fixture-before-initialize.json')
    fixture['initialRuntimeContext'] = read(recording / 'initial-runtime-context.json')
    sources = ['fixture-before-initialize.json', 'initial-runtime-context.json', 'events.jsonl', 'complete.json', 'frames.jsonl', 'clocks.jsonl', 'sources.json']
    provenance = dict(recording=str(recording.resolve()), acceptedInputDeadlineFrames=10,
                      files=[dict(path=name, sha256=hashlib.sha256((recording / name).read_bytes()).hexdigest()) for name in sources],
                      full_equivalence_verified=False)
    output.mkdir(parents=True)
    (output / '.gitignore').write_text('*\n', encoding='utf-8')
    for name, value in [('fixture.json', fixture), ('plan.json', plan), ('provenance.json', provenance)]:
        (output / name).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(inputs=len(steps), controls=len(controls), output=str(output))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recording', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    prepare(args.recording, args.output)
