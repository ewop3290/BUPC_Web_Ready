"""Exercise the real Streamlit app with an isolated database."""
from pathlib import Path
import tempfile
import unittest
from streamlit.testing.v1 import AppTest
import os
from unittest import mock
import storage


class AppWorkflowTests(unittest.TestCase):
    @mock.patch.dict(os.environ, {'BUPC_ADMIN_PASSWORD': 'test-admin'})
    def test_operator_workflow(self):
        old_db = storage.DB
        with tempfile.TemporaryDirectory() as tmp:
            storage.DB = Path(tmp) / 'ui.sqlite3'
            try:
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py'), default_timeout=20).run()

                def check():
                    self.assertFalse(app.exception, [x.message for x in app.exception])

                def button(label):
                    return next(b for b in app.button if b.label == label)

                def field(label):
                    return next(f for f in app.text_input if f.label == label)

                check()
                field('Admin password').input('test-admin')
                button('Unlock admin controls').click().run()
                check()
                before = len(app.session_state.setup_levels)
                button('Add new level').click().run()
                check()
                self.assertEqual(len(app.session_state.setup_levels), before + 1)
                app.button(key='delete_level_0').click().run()
                check()
                self.assertEqual(len(app.session_state.setup_levels), before)
                field('New tournament name').input('Test Tournament')
                button('Start new tournament').click().run()
                check()
                # Reload after setup, like refreshing the browser after creating an event.
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py'), default_timeout=20)
                app.session_state.admin = True
                app.session_state.page = 'Registration'
                app.run()
                for name in ('Alice', 'Bob'):
                    field('First and last name').input(name)
                    button('Sign in / Rebuy').click().run()
                    check()
                app.radio(key='page').set_value('Seating').run()
                button('Randomize seats').click().run()
                check()
                self.assertEqual(len(storage.current()['seats']['tables'][0]), 2)
                self.assertFalse(button('Randomize seats').disabled)
                button('Randomize seats').click().run()
                check()
                self.assertFalse(app.multiselect)
                app.radio(key='page').set_value('Clock').run()
                button('▶ Start / Resume').click().run()
                check()
                self.assertIsNotNone(storage.current()['clock']['started_at'])
                button('Ⅱ Pause').click().run()
                check()
                app.radio(key='page').set_value('Registration').run()
                button('End Registration').click().run()
                check()
                self.assertEqual(app.radio(key='page').value, 'Players')
                rebuy = next(f for f in app.number_input if f.label == 'Rebuys')
                rebuy.set_value(1).run()
                check()
                self.assertEqual(next(f for f in app.number_input if f.label == 'Entries').value, 2)
                self.assertEqual(next(f for f in app.number_input if f.label == 'Paid ($)').value, 20.0)
                # Changing a draft does not save or charge it twice.
                self.assertEqual(storage.current()['players'][0]['entries'], 1)
                app.run()
                self.assertEqual(next(f for f in app.number_input if f.label == 'Paid ($)').value, 20.0)
                field('Name').input('Alicia')
                button('Save').click().run()
                check()
                self.assertEqual(storage.current()['players'][0]['name'], 'Alicia')
                # Deleting a searched row must not delete hidden players.
                field('Search').input('Alicia').run()
                next(b for b in app.button if b.label == '×').click().run()
                check()
                self.assertEqual(len(storage.current()['players']), 2)
                button('Save').click().run()
                check()
                self.assertEqual([p['name'] for p in storage.current()['players']], ['Bob'])
                field('Search').input('').run()
                next(b for b in app.button if b.label == '×').click().run()
                button('Save').click().run()
                check()
                self.assertEqual(storage.current()['players'], [])
                self.assertIsNone(storage.current()['seats'])
                app.radio(key='page').set_value('Setup').run()
                check()
            finally:
                storage.DB = old_db
