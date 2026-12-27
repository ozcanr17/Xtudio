import unittest

import test_matrix_data
import test_matrix_screen
import test_matrix_web
import test_matrix_windows
from action_matrix import KINDS
from automation.actions import ACTIONS

ALWAYS = {("web.dialog_text", "olumsuz")}
CASES = [case for module in (test_matrix_web, test_matrix_data, test_matrix_screen, test_matrix_windows) for case in module.table.cases]


class CompleteMatrixTests(unittest.TestCase):
    def test_every_action_has_a_positive_a_negative_and_an_edge_case(self):
        present = {(case.action, case.kind) for case in CASES}
        self.assertEqual({(action, kind) for action in ACTIONS for kind in KINDS} - present - ALWAYS, set())
        self.assertEqual({case.action for case in CASES} - set(ACTIONS), set())

    def test_every_case_says_what_it_tries(self):
        for case in CASES:
            with self.subTest(case.action):
                self.assertTrue(case.name and (not case.known or case.known.startswith(("A2-", "A3-"))))
        named = [(case.action, case.kind, case.name, str(case.target)) for case in CASES]
        self.assertEqual(len(named), len(set(named)))


if __name__ == "__main__":
    unittest.main()
