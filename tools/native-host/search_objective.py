"""Objectives over native results, not a battle model or official raid score."""


def score_native_result(final, valid, objective, boss=None):
    # A captured Geburah TimeOut had IsPlayerWin=True and Winner=Group02.
    # Only the completed native Clear/Group01 summary counts as a clear.
    win = (final['summary']['EndType']['label'] == 'Clear' and
           final['summary']['Winner']['label'] == 'Group01')
    if objective == 'win-frames':
        return (final['battle']['RemainGameTimeFrame'] if valid and win else
                (-1 if valid else -2)), win, None
    if objective != 'raid-progress':
        raise ValueError('Unsupported native search objective')
    rate = int(boss['RaidBossHPRate'])
    if not 0 <= rate <= 10000:
        raise RuntimeError('Native raid HP rate outside supported range')
    duration = final['battle']['CurrentGameTimeFrame'] + final['battle']['RemainGameTimeFrame']
    # Scale progress into frame units to preserve the scheduler's temperature
    # scale. A clear always outranks a loss, followed by remaining game frames.
    fitness = (duration + final['battle']['RemainGameTimeFrame'] if win else
               (10000-rate) * duration / 10000) if valid else -1
    return fitness, win, dict(remainingHPRate=rate, damage=int(boss['CurrentBattlePlayerDamage']), durationFrames=duration)
