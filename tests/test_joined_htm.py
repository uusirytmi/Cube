import unittest

from tools.joined_htm import OUTPUT, build, counts, render


class JoinedHtmTests(unittest.TestCase):
    def test_turns_cancel_only_across_the_requested_boundaries(self):
        # routes/evaluation case 1, fixed: the first macro ends with D' and the next starts with D.
        self.assertEqual(counts(["U L D L' U' D'", "D L' F'"], []), (9, 7, 7))
        # Opposite faces still commute when two macros are joined.
        self.assertEqual(counts(["D'", "U D'"], []), (3, 2, 2))
        # Within-phase joining keeps the E/C boundary; only the full join crosses it.
        self.assertEqual(counts(["R"], ["R'"]), (2, 2, 0))
        self.assertEqual(counts([], []), (0, 0, 0))

    def test_checked_in_report_matches_archived_solutions(self):
        self.assertEqual(OUTPUT.read_text(encoding="utf-8"), render(build()))
