"""Search scheduling contracts only. These are not battle simulation tests."""
import random
import unittest
from search_algorithm import optimize
from search_controller import SearchController


class Contracts(unittest.TestCase):
    def test_budget_and_reproducibility(self):
        def run():
            count = 0
            def evaluate(genomes):
                nonlocal count
                rows = []
                for genome in genomes:
                    SearchController(genome, None)
                    # Constant fake objective tests scheduler bookkeeping ONLY.
                    rows.append(dict(id=count, fitness=1, valid=True, genome=genome,
                                     expandedAxis=dict(kind='axis', slots=[dict(characterId='1', atFrame=100)])))
                    count += 1
                return rows
            result = optimize(evaluate, random.Random(17), 352, 'alns_uniform', 32)
            self.assertEqual(count, 352)
            self.assertEqual(result['evaluations'], 352)
            self.assertEqual({r['phase'] for r in result['history']}, {'initialize', 'rebuild', 'full_axis_refine'})
            return result
        self.assertEqual(run(), run())

    def test_reject_budget_before_simulation(self):
        with self.assertRaises(ValueError):
            optimize(None, random.Random(1), 300, 'alns_uniform', 128)

    def test_multi_seed_refinement_keeps_actions_from_the_longer_replay(self):
        proposed = []

        def evaluate(genomes):
            rows = []
            for genome in genomes:
                rows.append(dict(id=len(proposed), fitness=1, valid=True, genome=genome,
                                 seedResults=[dict(expandedAxis=dict(slots=[{}] * n)) for n in (5, 20)]))
                proposed.append(genome)
            return rows

        optimize(evaluate, random.Random(17), 257, 'random', 1, multi_seed=True)
        self.assertEqual(len(proposed), 257)
        self.assertEqual(proposed[-1]['kind'], 'sequence')
        self.assertGreaterEqual(len(proposed[-1]['slots']), 20)
        controller = SearchController(proposed[-1], None)
        for _ in controller.slots:
            controller.advance_slot(3000)
        self.assertIsNone(controller.next_frame)

    def test_finish_cannot_submit(self):
        controller = SearchController(dict(kind='program', slots=[dict(hand=0, wait=0)]), None)
        controller.pending = {'dummy': True}
        calls = []
        def tick(frame, submit):
            calls.append((frame, submit))
            controller.pending = None
        controller.tick = tick
        controller.finish(dict(battle=dict(CurrentFrame=42), skillUses=[]))
        self.assertEqual(calls, [(42, False)])

    def test_late_acceptance_stays_invalid_without_aborting_the_batch(self):
        controller = SearchController(dict(kind='program', slots=[dict(hand=0, wait=0)]), None)
        late = dict(frame='1625', characterId='10106', cost=3, level=5)
        final = dict(battle=dict(CurrentFrame=7200), skillUses=[late])
        with self.assertRaises(RuntimeError):
            controller.finish(final)
        controller.valid = False
        controller.rejections = [dict(frame=1623, reason='native_acceptance_deadline')]
        result = controller.finish(final)
        self.assertFalse(result['valid'])
        self.assertEqual(result['unmatchedNativeSkillUses'], [late])


if __name__ == '__main__':
    unittest.main()
