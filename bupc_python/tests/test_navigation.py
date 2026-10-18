from pathlib import Path
import tempfile
import unittest
from streamlit.testing.v1 import AppTest
import engine
import storage


class NavigationTests(unittest.TestCase):
    def test_clock_return_is_silent_and_future_levels_still_sound(self):
        original = storage.DB
        with tempfile.TemporaryDirectory() as directory:
            storage.DB = Path(directory) / 'test.db'
            try:
                storage.create('Test', engine.DEFAULTS)
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py'), default_timeout=20)
                app.session_state.admin = True
                app.session_state.page = 'Clock'
                app.run()
                app.button(key='clock_sound_test').click().run()
                self.assertIn('clock_audio_event', app.session_state)
                app.radio(key='page').set_value('Registration').run()
                app.radio(key='page').set_value('Clock').run()
                self.assertNotIn('clock_audio_event', app.session_state)
                app.radio(key='page').set_value('Seating').run()
                t = storage.current()
                storage.mutate(t['id'], lambda t: t['clock'].update(elapsed=900))
                app.radio(key='page').set_value('Clock').run()
                self.assertNotIn('clock_audio_event', app.session_state)
                app.button(key='clock_next').click().run()
                self.assertIn('clock_audio_event', app.session_state)
                self.assertFalse(app.exception)
            finally:
                storage.DB = original

    def test_delete_middle_row_preserves_edits_and_adds_at_bottom(self):
        original = storage.DB
        with tempfile.TemporaryDirectory() as directory:
            storage.DB = Path(directory)/'test.db'
            try:
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py'), default_timeout=20)
                app.session_state.admin = True
                app.session_state.page = 'Setup'
                app.run()
                count = len(app.session_state.setup_levels)
                app.number_input(key='blind_0_2_big').set_value(555).run()
                app.button(key='delete_level_1').click().run()
                self.assertEqual(len(app.session_state.setup_levels), count-1)
                self.assertEqual(app.session_state.setup_levels[1]['big'], 555)
                next(b for b in app.button if b.label=='Add new level').click().run()
                self.assertEqual(len(app.session_state.setup_levels), count)
                self.assertEqual(app.session_state.setup_levels[-1],app.session_state.setup_levels[-2])
                self.assertFalse(app.exception)
            finally:
                storage.DB = original
