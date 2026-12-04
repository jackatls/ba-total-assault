"""Regression checks using summary values observed in actual native battles."""
import unittest
from search_objective import score_native_result


class NativeResultScoring(unittest.TestCase):
    def test_geburah_timeout_is_not_clear_despite_player_win_flag(self):
        final = dict(battle=dict(IsPlayerWin=True, CurrentGameTimeFrame=7200, RemainGameTimeFrame=0),
                     summary=dict(EndType=dict(label='TimeOut'), Winner=dict(label='Group02')))
        boss = dict(CurrentBattlePlayerDamage='17964417', RaidBossHPRate='8659')
        fitness, win, progress = score_native_result(final, True, 'raid-progress', boss)
        self.assertFalse(win)
        self.assertEqual(fitness, 965.52)
        self.assertEqual(progress['damage'], 17964417)
        self.assertEqual(score_native_result(final, True, 'win-frames')[0], -1)
        self.assertEqual(score_native_result(final, False, 'raid-progress', boss)[0], -1)

    def test_recorded_binah_clear_preserves_remaining_frame_objective(self):
        final = dict(battle=dict(IsPlayerWin=True, CurrentGameTimeFrame=1511, RemainGameTimeFrame=3889),
                     summary=dict(EndType=dict(label='Clear'), Winner=dict(label='Group01')))
        self.assertEqual(score_native_result(final, True, 'win-frames'), (3889, True, None))


if __name__ == '__main__':
    unittest.main()
