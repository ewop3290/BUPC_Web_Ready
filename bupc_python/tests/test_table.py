from copy import deepcopy
import unittest
import engine


def table(t):
    return {p['id']: {'Name': p['name'], 'Entries': p['entries'],
            'Rebuys': p['entries']-1, 'Paid ($)': p['spent_cents']/100,
            'Remaining': p['active'], 'E-Board': p['eboard']} for p in t['players']}


class PlayerTableTests(unittest.TestCase):
    def setUp(self):
        self.t = engine.new_tournament('Test', engine.DEFAULTS)
        engine.register(self.t, 'Alice', 10)
        engine.register(self.t, 'Bob', 10)
        self.pid = self.t['players'][0]['id']

    def test_edit_all_fields_and_keep_player_id_and_paid(self):
        engine.randomize_seats(self.t)
        seats = deepcopy(self.t['seats'])
        rows = table(self.t)
        rows[self.pid].update(Name='Alicia', Rebuys=2, **{'Paid ($)': 27.50, 'Remaining': False, 'E-Board': True})
        engine.save_player_table(self.t, rows)
        p = self.t['players'][0]
        self.assertEqual((p['name'], p['entries'], p['spent_cents'], p['active'], p['eboard']), ('Alicia', 3, 2750, False, True))
        self.assertEqual(self.t['seats'], seats)
        self.assertEqual(engine.totals(self.t)['chips'], 40000)
        self.assertEqual(engine.totals(self.t)['remaining'], 1)
        rows = table(self.t)
        rows[self.pid]['Entries'] = 5
        engine.save_player_table(self.t, rows)
        self.assertEqual(self.t['players'][0]['entries'], 5)
        self.assertEqual(self.t['players'][0]['spent_cents'], 2750)

    def test_reject_invalid_table_atomically(self):
        original = deepcopy(self.t)
        for edits in ({'Entries': 4, 'Rebuys': 1}, {'Name': 'Bob'}, {'Paid ($)': -1}, {'Entries': 1.5}):
            rows = table(self.t)
            rows[self.pid].update(edits)
            with self.assertRaises(ValueError):
                engine.save_player_table(self.t, rows)
            self.assertEqual(self.t, original)

    def test_remove_player_excludes_all_entries_money_and_seats(self):
        engine.register(self.t, 'Alice', 15)
        engine.randomize_seats(self.t)
        rows = table(self.t)
        del rows[self.pid]
        engine.save_player_table(self.t, rows, {self.pid})
        stats = engine.totals(self.t)
        self.assertEqual((stats['players'], stats['remaining'], stats['entries'],
                          stats['rebuys'], stats['pool'], stats['average']),
                         (1, 1, 1, 0, 10, 10000))
        self.assertNotIn(self.pid, self.t['seats']['selected_ids'])
        self.assertTrue(all(self.pid not in row for row in self.t['seats']['tables']))
        bob = self.t['players'][0]['id']
        engine.save_player_table(self.t, {}, {bob})
        self.assertIsNone(self.t['seats'])
        self.assertEqual(engine.totals(self.t)['average'], 0)
        self.assertEqual(engine.totals(self.t)['pool'], 0)
