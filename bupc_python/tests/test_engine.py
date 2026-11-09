import unittest
import random
from copy import deepcopy
import tempfile
from pathlib import Path
import engine as e
import storage

class TournamentTests(unittest.TestCase):
    def event(self):
        return e.new_tournament('Test', e.DEFAULTS)

    def test_balanced_unique_seats_for_one_to_160_players(self):
        for capacity in (7,8,9):
            for size in range(1,161):
                t = self.event()
                for i in range(size): e.register(t, f'Player {i}', 10)
                e.register(t, 'Player 0', 10)
                e.randomize_seats(t, capacity, rng=random.Random(4))
                tables = t['seats']['tables']
                sizes = list(map(len,tables))
                ids = [pid for table in tables for pid in table]
                self.assertEqual(len(ids), size)
                self.assertEqual(len(set(ids)),size)
                self.assertLessEqual(max(sizes),capacity)
                self.assertLessEqual(max(sizes)-min(sizes),1)

    def test_late_entries_do_not_change_seats(self):
        t = self.event()
        e.register(t,'Alice',10)
        e.randomize_seats(t)
        old = deepcopy(t['seats'])
        e.register(t,'Bob',10)
        e.register(t,'alice',10)
        self.assertEqual(t['seats'],old)
        self.assertEqual(e.totals(t)['entries'],3)

    def test_chips_and_elimination_and_reentry(self):
        t = self.event()
        e.register(t,'Alice',10)
        e.register(t,'Bob',10)
        e.register(t,'Alice',10)
        t['players'][1]['active'] = False
        s = e.totals(t)
        self.assertEqual((s['players'],s['entries'],s['rebuys'],s['remaining']), (2,3,1,1))
        self.assertEqual(s['average'],30000)
        e.register(t,'Bob',5)
        self.assertEqual(e.totals(t)['average'],20000)
        for p in t['players']: p['active']=False
        self.assertEqual(e.totals(t)['average'],0)

    def test_timer_boundaries_pause_resume_and_finish(self):
        t = self.event()
        t['config']['levels'] = [{'small':1,'big':2,'ante':0,'minutes':1} for _ in range(3)]
        e.clock_command(t,'start',1000)
        self.assertEqual(e.clock_view(t,1059)['remaining'],1)
        self.assertEqual(e.clock_view(t,1060)['index'],1)
        e.clock_command(t,'pause',1070)
        self.assertEqual(e.clock_view(t,5000)['remaining'],50)
        e.clock_command(t,'start',5000)
        self.assertEqual(e.clock_view(t,5051)['index'],2)
        self.assertTrue(e.clock_view(t,9999)['finished'])
        e.clock_command(t,'restart',9999)
        self.assertFalse(e.clock_view(t,9999)['finished'])
        self.assertEqual(e.clock_view(t,9999)['remaining'],60)

    def test_edit_mixed_price_and_name_preserves_seat(self):
        t=self.event()
        e.register(t,'Alice',10)
        e.register(t,'Alice',5)
        e.register(t,'Bob',10)
        e.randomize_seats(t)
        p=t['players'][0]
        e.edit_player(t,p['id'],'Alicia',2,7.5,False,True)
        self.assertEqual(p['spent_cents'],1500)
        self.assertTrue(any(p['id'] in table for table in t['seats']['tables']))
        e.edit_player(t,p['id'],'Alicia',3,12,True,True)
        self.assertEqual(p['spent_cents'],3600)
        with self.assertRaises(ValueError): e.edit_player(t,p['id'],'bob',3,12,True,False)

    def test_invalid_settings_and_closed_registration(self):
        with self.assertRaises(ValueError): e.settings(10000,10,True,[])
        with self.assertRaises(ValueError): e.settings(0,10,True,e.DEFAULTS['levels'])
        with self.assertRaises(ValueError): e.cents(float('nan'))
        t=self.event(); t['registration_open']=False
        with self.assertRaises(ValueError): e.register(t,'Alice',10)

    def test_database_defaults_restart_and_conflict(self):
        old=storage.DB
        try:
            with tempfile.TemporaryDirectory() as tmp:
                storage.DB=Path(tmp)/'test.db'
                config=e.settings(15000,15,False,[{'small':100,'big':200,'ante':200,'minutes':20}])
                storage.create('First',config)
                t=storage.current()
                storage.mutate(t['id'],lambda x:e.register(x,'Alice',15))
                self.assertEqual(storage.current()['players'][0]['name'],'Alice')
                with self.assertRaises(ValueError): storage.mutate(t['id'],lambda x:None, t['revision'])
                self.assertEqual(storage.defaults(),config)
                storage.create('Second',storage.defaults())
                storage.resume(t['id'])
                self.assertEqual(storage.current()['players'][0]['name'],'Alice')
        finally: storage.DB=old

if __name__=='__main__': unittest.main()
