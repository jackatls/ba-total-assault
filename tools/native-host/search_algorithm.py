"""Budgeted uniform LNS and unrestricted exact-axis refinement (no tactics)."""
import copy
import json
import math


def random_program(rng, length=None):
    return dict(kind='program', slots=[dict(hand=rng.randrange(3), wait=rng.randrange(301))
                                     for _ in range(length or rng.randint(3, 12))])


def optimize(evaluate, rng, budget, method, refine_budget=128):
    if method not in ('random', 'alns_uniform') or budget < 256:
        raise ValueError('Supported methods require at least 256 evaluations')
    if not 0 <= refine_budget <= budget - 256:
        raise ValueError('Refinement must leave 256 initialization evaluations')
    used, best, archive, history = 0, None, {}, []

    def score(genomes, phase):
        nonlocal used, best
        if len(genomes) > budget-used:
            raise RuntimeError('Evaluation budget exceeded')
        rows = evaluate(genomes)
        for row in rows:
            used += 1
            if best is None or row['fitness'] > best['fitness']:
                best = row
            key = json.dumps(row['genome'], sort_keys=True)
            if row['valid']:
                archive[key] = row
            history.append(dict(evaluations=used, phase=phase, fitness=row['fitness'], best=best['fitness'], id=row['id']))
        if len(archive) > 32:
            ranked = sorted(archive.items(), key=lambda x:x[1]['fitness'], reverse=True)
            archive.clear()
            archive.update(ranked[:32])
        return rows

    initial = score([random_program(rng) for _ in range(256)], 'initialize')
    current = max(initial, key=lambda x:x['fitness'])
    coarse_limit = budget-refine_budget
    while used < coarse_limit:
        if method == 'random':
            score([random_program(rng) for _ in range(min(32, coarse_limit-used))], 'random')
            continue
        programs = [r for r in archive.values() if r['genome']['kind'] == 'program']
        if programs and rng.random() < 0.1:
            current = rng.choice(programs)
        slots = copy.deepcopy(current['genome']['slots'])
        count = rng.randint(1, min(6, len(slots)))
        # Two equiprobable destruction operators: scattered and contiguous.
        if rng.randrange(2):
            indices = set(rng.sample(range(len(slots)), count))
        else:
            start = rng.randrange(len(slots)-count+1)
            indices = set(range(start, start+count))
        removed = [s for i,s in enumerate(slots) if i in indices]
        partial = [s for i,s in enumerate(slots) if i not in indices]
        rebuilt = None
        for removed_slot in removed:
            candidates = []
            for _ in range(min(8, coarse_limit-used)):
                trial = copy.deepcopy(partial)
                # Uniform reconstruction choice: fresh slot or new hand with
                # retained wait. The simulator decides which proposal survives.
                slot = random_program(rng, 1)['slots'][0] if rng.randrange(2) else dict(hand=rng.randrange(3), wait=removed_slot['wait'])
                trial.insert(rng.randrange(len(trial)+1), slot)
                candidates.append(dict(kind='program', slots=trial))
            if not candidates:
                break
            rebuilt = max(score(candidates, 'rebuild'), key=lambda x:x['fitness'])
            partial = rebuilt['genome']['slots']
        if rebuilt:
            temperature = max(1.0, 180.0*(1-used/budget))
            delta = rebuilt['fitness']-current['fitness']
            if delta >= 0 or rng.random() < math.exp(delta/temperature):
                current = rebuilt
    # Freeze best cyclic axis, then mutate individual actions independently.
    current = best
    while used < budget:
        slots = current['expandedAxis']['slots']
        if not slots:
            score([random_program(rng)], 'empty_axis_fallback')
            current = best
            continue
        candidates = []
        for _ in range(min(8, budget-used)):
            trial = copy.deepcopy(slots)
            index = rng.randrange(len(trial))
            op = rng.randrange(4)
            if op == 0:
                trial[index]['atFrame'] = max(0, trial[index]['atFrame'] + rng.choice((-30, -10, -3, -1, 1, 3, 10, 30)))
            elif op == 1 and len(trial) > 1:
                other = (index+1) % len(trial)
                trial[index]['characterId'], trial[other]['characterId'] = trial[other]['characterId'], trial[index]['characterId']
            elif op == 2 and len(trial) > 1:
                trial.pop(index)
            elif len(trial) < 256:
                trial.append(dict(characterId=rng.choice(slots)['characterId'], atFrame=rng.randrange(max(s['atFrame'] for s in slots)+31)))
            trial.sort(key=lambda s:s['atFrame'])
            candidates.append(dict(kind='axis', slots=trial))
        candidate = max(score(candidates, 'full_axis_refine'), key=lambda x:x['fitness'])
        if candidate['valid'] and candidate['fitness'] >= current['fitness']:
            current = candidate
    return dict(method=method, evaluations=used, best=best, archive=list(archive.values()), history=history,
                rng_state=rng.getstate(), refine_budget=refine_budget)
