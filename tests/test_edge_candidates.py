import unittest

from acm.catalog import catalog
from acm.cubie import SOLVED, apply
from acm.edge_candidates import PURE_THREE_CYCLE, edge_candidates
from acm.reduce import normalized
from acm.stickers import replay


class EdgeCandidateTests(unittest.TestCase):
    def test_every_projected_cycle_has_distinct_alpha_side_effects(self):
        baseline = catalog("E", cyclic=True)
        index = edge_candidates()
        self.assertEqual(set(index), set(baseline))
        for edge, choices in index.items():
            with self.subTest(edge=edge):
                by_corner = {(c.effect.cp, c.effect.co): c for c in choices}
                self.assertEqual(len(choices), len(by_corner))
                self.assertGreaterEqual(len(choices), 2)
                original = apply(SOLVED, baseline[edge])
                replacement = by_corner[original.cp, original.co]
                self.assertLessEqual(len(replacement.word), len(normalized(baseline[edge])))
                self.assertTrue(all(c.source == "alpha" for c in choices))

    def test_pure_option_extends_the_same_keys(self):
        alpha = edge_candidates()
        extended = edge_candidates(include_pure=True)
        self.assertEqual(set(alpha), set(extended))
        prototype = apply(SOLVED, PURE_THREE_CYCLE)
        choices = extended[prototype.ep, prototype.eo]
        self.assertTrue(any(c.effect == prototype and len(c.word) <= 6 for c in choices))
        for key, choices in extended.items():
            self.assertEqual(tuple(c for c in choices if c.source == "alpha"), alpha[key])
            pure = [c for c in choices if c.source == "singmaster"]
            self.assertLessEqual(len(pure), 1)
            for c in pure:
                self.assertEqual((c.effect.cp, c.effect.co), (SOLVED.cp, SOLVED.co))

    def test_full_action_and_sticker_replay_of_every_candidate(self):
        for key, choices in edge_candidates(include_pure=True).items():
            ranking = [(len(c.word), c.word) for c in choices]
            self.assertEqual(ranking, sorted(ranking))
            for c in choices:
                self.assertEqual((c.effect.ep, c.effect.eo), key)
                self.assertEqual(normalized(c.word), c.word)
                self.assertEqual(apply(SOLVED, c.word), c.effect)
                self.assertEqual(replay(SOLVED, c.word), c.effect)
