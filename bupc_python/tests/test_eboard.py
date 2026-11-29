"""E-Board list, even spreading across tables, and seats 1 and 5."""
import random
import unittest
import engine as e


def event(regular, board):
    t = e.new_tournament('Test', e.DEFAULTS)
    for i in range(regular): e.register(t, f'Player {i}', 10)
    for i in range(board): e.register(t, f'Board {i}', 10, eboard=True)
    return t


class EBoardSeatingTests(unittest.TestCase):
    def test_board_spread_evenly_seats_one_and_eight_and_tables_balanced(self):
        rng = random.Random(7)
        for capacity in (7, 8, 9):
            for total in range(1, 81):
                for board in {0, 1, 2, 3, total // 4, total // 2, total}:
                    if board > total: continue
                    t = event(total - board, board)
                    e.randomize_seats(t, capacity, include_eboard=True, rng=rng)
                    is_board = {p['id']: p['eboard'] for p in t['players']}
                    tables = t['seats']['tables']
                    sizes = [len(x) for x in tables]
                    shares = [sum(is_board[pid] for pid in x) for x in tables]
                    seated = [pid for x in tables for pid in x]
                    msg = (capacity, total, board)
                    self.assertEqual(sorted(seated), sorted(is_board), msg)
                    self.assertLessEqual(max(sizes), capacity, msg)
                    self.assertLessEqual(max(sizes) - min(sizes), 1, msg)
                    self.assertLessEqual(max(shares) - min(shares), 1, msg)
                    for table, share in zip(tables, shares):
                        if share >= 1:
                            self.assertTrue(is_board[table[0]], msg)
                        if share >= 2:
                            self.assertTrue(is_board[table[0]], msg)
                            self.assertTrue(is_board[table[min(5, len(table)) - 1]], msg)

    def test_two_per_table_when_enough(self):
        t = event(14, 6)  # 20 players, 8-max -> 3 tables
        e.randomize_seats(t, 8, include_eboard=True, rng=random.Random(1))
        board = {p['id'] for p in t['players'] if p['eboard']}
        self.assertEqual([sum(pid in board for pid in x) for x in t['seats']['tables']], [2, 2, 2])

    def test_draw_is_random(self):
        draws = set()
        for seed in range(20):
            t = event(14, 6)
            for p in t['players']: p['id'] = p['name']
            e.randomize_seats(t, 8, include_eboard=True, rng=random.Random(seed))
            draws.add(str(t['seats']['tables']))
        self.assertGreater(len(draws), 15)

    def test_excluding_board_still_works(self):
        t = event(10, 3)
        e.randomize_seats(t, 8, include_eboard=False, rng=random.Random(2))
        seated = {pid for x in t['seats']['tables'] for pid in x}
        self.assertFalse(any(p['eboard'] for p in t['players'] if p['id'] in seated))


class RosterTests(unittest.TestCase):
    def test_clean_roster(self):
        self.assertEqual(e.clean_roster('Alex Kim\n alex  kim \n\nJin Noh, Sam Park'),
                         ['Alex Kim', 'Jin Noh', 'Sam Park'])

    def test_registration_marks_roster_members(self):
        t = e.new_tournament('Test', e.DEFAULTS)
        e.register(t, 'alex kim', 10, roster=['Alex Kim'])
        e.register(t, 'Someone', 10, roster=['Alex Kim'])
        self.assertEqual({p['name']: p['eboard'] for p in t['players']},
                         {'alex kim': True, 'Someone': False})

    def test_saving_roster_marks_current_players(self):
        t = event(2, 0)
        self.assertEqual(e.mark_roster(t, ['Player 1']), ['Player 1'])
        self.assertEqual([p['eboard'] for p in t['players']], [False, True])
        self.assertEqual(e.mark_roster(t, ['Player 1']), [])


if __name__ == '__main__':
    unittest.main()
