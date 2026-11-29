"""Knockouts recorded on the points website uncheck kiosk players."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
import engine as e
import points_sync
import storage

APP = str(Path(__file__).resolve().parents[1] / 'app.py')


def firestore_doc(doc_id, name, kind, results):
    return {'document': {
        'name': 'projects/p/databases/(default)/documents/tournaments/' + doc_id,
        'fields': {'name': {'stringValue': name}, 'type': {'stringValue': kind},
                   'isActive': {'booleanValue': True},
                   'results': {'arrayValue': {'values': [
                       {'mapValue': {'fields': {'name': {'stringValue': n},
                                                'rank': {'integerValue': str(i + 1)},
                                                'knockouts': {'integerValue': '0'}}}}
                       for i, n in enumerate(results)]}}}}}


class KnockoutRuleTests(unittest.TestCase):
    def event(self, *names):
        t = e.new_tournament('Test', e.DEFAULTS)
        for name in names:
            e.register(t, name, 10)
        return t

    def active(self, t):
        return {p['name']: p['active'] for p in t['players']}

    def test_knockout_unchecks_matching_player_ignoring_case_and_spaces(self):
        t = self.event('Alex Kim', 'Jin Noh')
        out, back, unmatched = e.apply_knockouts(t, ['alex  kim'])
        self.assertEqual(out, ['Alex Kim'])
        self.assertEqual(self.active(t), {'Alex Kim': False, 'Jin Noh': True})
        self.assertEqual((back, unmatched), ([], []))

    def test_rebuy_is_not_undone_until_knocked_out_again(self):
        t = self.event('Alex Kim')
        e.apply_knockouts(t, ['Alex Kim'])
        e.register(t, 'Alex Kim', 10)  # rebuy at the kiosk
        self.assertEqual(e.apply_knockouts(t, ['Alex Kim'])[0], [])
        self.assertTrue(t['players'][0]['active'])
        self.assertFalse(e.knockouts_pending(t, ['Alex Kim']))
        self.assertEqual(e.apply_knockouts(t, ['Alex Kim', 'Alex Kim'])[0], ['Alex Kim'])
        self.assertFalse(t['players'][0]['active'])

    def test_deleted_knockout_rechecks_player(self):
        t = self.event('Alex Kim')
        e.apply_knockouts(t, ['Alex Kim'])
        out, back, _ = e.apply_knockouts(t, [])
        self.assertEqual(back, ['Alex Kim'])
        self.assertTrue(t['players'][0]['active'])
        self.assertNotIn('ko_synced', t['players'][0])

    def test_unknown_names_are_reported_not_applied(self):
        t = self.event('Alex Kim')
        self.assertEqual(e.apply_knockouts(t, ['Someone Else'])[2], ['Someone Else'])
        self.assertTrue(t['players'][0]['active'])

    def test_manual_save_keeps_sync_marker(self):
        t = self.event('Alex Kim')
        e.apply_knockouts(t, ['Alex Kim'])
        p = t['players'][0]
        row = {'Name': p['name'], 'Entries': 1, 'Rebuys': 0, 'Paid ($)': 10.0,
               'Remaining': True, 'E-Board': False}
        e.save_player_table(t, {p['id']: row})
        self.assertEqual(t['players'][0]['ko_synced'], 1)
        self.assertFalse(e.knockouts_pending(t, ['Alex Kim']))

    def test_parse_firestore_response(self):
        parsed = points_sync.parse_tournaments(
            [{'readTime': 'x'}, firestore_doc('abc', 'Fall KO', 'KO', ['B', 'A'])])
        self.assertEqual(parsed, [{'id': 'abc', 'name': 'Fall KO', 'type': 'KO',
                                   'eliminated': ['B', 'A']}])

    def test_disabled_without_project_id(self):
        with patch.dict(os.environ, {'POINTS_FIREBASE_PROJECT_ID': ''}):
            self.assertFalse(points_sync.enabled())
            self.assertEqual(points_sync.active_tournaments(), [])

    def test_rate_limit_message_and_backoff(self):
        import io, urllib.error
        points_sync._cache.update(at=0.0, key=None, value=None, error=None)
        body = io.BytesIO(b'{"error": {"message": "Quota exceeded."}}')
        refused = urllib.error.HTTPError('u', 429, 'Too Many Requests', {}, body)
        with patch.dict(os.environ, {'POINTS_FIREBASE_PROJECT_ID': 'demo', 'POINTS_FIREBASE_API_KEY': ''}), \
                patch.object(points_sync, '_fetch', side_effect=refused) as fetch:
            for _ in range(3):
                with self.assertRaises(ValueError) as caught:
                    points_sync.active_tournaments()
            self.assertIn('Quota exceeded.', str(caught.exception))
            self.assertIn('POINTS_FIREBASE_API_KEY', str(caught.exception))
            self.assertEqual(fetch.call_count, 1)
        points_sync._cache.update(at=0.0, key=None, value=None, error=None)


class KnockoutSyncAppTests(unittest.TestCase):
    def test_app_unchecks_player_and_shows_unmatched_names(self):
        old_db = storage.DB
        points_sync._cache.update(at=0.0, key=None, value=None, error=None)
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {'POINTS_FIREBASE_PROJECT_ID': 'demo'}), \
                patch.object(points_sync, '_fetch', return_value=[
                    {'id': 'fs1', 'name': 'Fall KO', 'type': 'KO',
                     'eliminated': ['bob', 'Not Registered']}]):
            storage.DB = Path(tmp) / 'sync.sqlite3'
            try:
                storage.create('Kiosk Event', e.DEFAULTS)
                tid = storage.current()['id']
                for name in ('Alice', 'Bob'):
                    storage.mutate(tid, lambda t, n=name: e.register(t, n, 10))
                app = AppTest.from_file(APP, default_timeout=20)
                app.session_state.admin = True
                app.session_state.page = 'Players'
                app.run()
                self.assertFalse(app.exception, [x.message for x in app.exception])
                t = storage.current()
                self.assertEqual({p['name']: p['active'] for p in t['players']},
                                 {'Alice': True, 'Bob': False})
                self.assertEqual(t['points_link']['id'], 'fs1')
                self.assertIn('Knocked out: Bob', [s.value for s in app.success])
                self.assertTrue(any('Not Registered' in w.value for w in app.warning))
                # A second run makes no further changes.
                revision = t['revision']
                app.run()
                self.assertEqual(storage.current()['revision'], revision)
            finally:
                storage.DB = old_db
                points_sync._cache.update(at=0.0, key=None, value=None, error=None)


if __name__ == '__main__':
    unittest.main()
