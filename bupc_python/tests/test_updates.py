"""Regression coverage for clock visibility, audio events and E-Board seating."""
import io
from pathlib import Path
import tempfile
import time
import unittest
import wave
from streamlit.testing.v1 import AppTest
import engine
import storage
from sounds import alert_wav, level_advanced


class UpdateTests(unittest.TestCase):
    def test_eboard_exclusion_toggle_and_individual_override(self):
        t = engine.new_tournament('Test', engine.DEFAULTS)
        engine.register(t, 'Board member', 10, True)
        engine.register(t, 'Player', 10)
        board_id, player_id = [p['id'] for p in t['players']]
        engine.randomize_seats(t)
        self.assertEqual(t['seats']['tables'], [[player_id]])
        self.assertEqual(t['seats']['excluded_ids'], [board_id])
        engine.randomize_seats(t, replace=True, include_eboard=True)
        self.assertEqual(set(t['seats']['tables'][0]), {board_id, player_id})
        engine.randomize_seats(t, replace=True, selected_ids=[board_id])
        self.assertEqual(t['seats']['tables'], [[board_id]])
        with self.assertRaises(ValueError):
            engine.randomize_seats(t, replace=True, selected_ids=[])
        with self.assertRaises(ValueError):
            engine.randomize_seats(t, replace=True, selected_ids=['unknown'])

    def test_rebuy_checkbox_preserves_or_sets_eboard(self):
        t = engine.new_tournament('Test', engine.DEFAULTS)
        engine.register(t, 'Alice', 10)
        engine.register(t, 'Alice', 10, True)
        engine.register(t, 'Alice', 10, False)
        self.assertTrue(t['players'][0]['eboard'])

    def test_audio_event_rules_and_valid_wave(self):
        self.assertFalse(level_advanced(None, 'a', 0))
        self.assertFalse(level_advanced(('a', 1), 'a', 1))
        self.assertFalse(level_advanced(('a', 1), 'a', 0))
        self.assertFalse(level_advanced(('a', 1), 'b', 2))
        self.assertTrue(level_advanced(('a', 1), 'a', 2))
        self.assertTrue(level_advanced(('a', 1), 'a', 4))
        first, second = alert_wav('one'), alert_wav('two')
        self.assertNotEqual(first, second)
        self.assertEqual(first, alert_wav('one'))
        with wave.open(io.BytesIO(first)) as sound:
            self.assertEqual(sound.getnchannels(), 1)
            self.assertGreater(sound.getnframes(), 15000)

    def test_clock_remains_rendered_after_controls_and_level_sound(self):
        old = storage.DB
        with tempfile.TemporaryDirectory() as tmp:
            storage.DB = Path(tmp) / 'clock.db'
            try:
                storage.create('Clock Regression', engine.DEFAULTS)
                t = storage.current()
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py'), default_timeout=20)
                app.session_state.admin = True
                app.session_state.page = 'Clock'
                app.run()

                def assert_clock():
                    self.assertFalse(app.exception, [e.message for e in app.exception])
                    boards = [m.value for m in app.markdown if 'timer-digits' in m.value]
                    self.assertEqual(len(boards), 1)
                    self.assertIn('SMALL BLIND / BIG BLIND', boards[0])
                    return boards[0]

                self.assertIn('15:00', assert_clock())
                for _ in range(3):
                    app.button(key='clock_start').click().run()
                    self.assertIn('RUNNING', assert_clock())
                    app.button(key='clock_pause').click().run()
                    self.assertIn('PAUSED', assert_clock())
                self.assertNotIn('clock_audio_event', app.session_state)
                app.button(key='clock_sound_test').click().run()
                assert_clock()
                event = app.session_state.clock_audio_event
                app.run()
                self.assertEqual(app.session_state.clock_audio_event, event)
                app.button(key='clock_start').click().run()
                self.assertEqual(app.session_state.clock_audio_event, event)
                # Simulate an elapsed first level while running, without waiting 15 minutes.
                storage.mutate(t['id'], lambda x: x['clock'].update(elapsed=900, started_at=time.time()))
                app.run()
                self.assertIn('LEVEL 2', assert_clock())
                self.assertNotEqual(app.session_state.clock_audio_event, event)
                event = app.session_state.clock_audio_event
                app.run()
                self.assertEqual(app.session_state.clock_audio_event, event)
                app.button(key='clock_pause').click().run()
                self.assertEqual(app.session_state.clock_audio_event, event)
                self.assertIn('PAUSED', assert_clock())
                app.button(key='clock_next').click().run()
                self.assertIn('LEVEL 3', assert_clock())
                self.assertNotEqual(app.session_state.clock_audio_event, event)
                # Read-only projector view uses the same rendering and sound controls.
                display = AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py'))
                display.query_params['view'] = 'display'
                display.run()
                self.assertFalse(display.exception)
                self.assertTrue(any('timer-digits' in m.value for m in display.markdown))
                self.assertFalse(any(b.key == 'clock_start' for b in display.button))
            finally:
                storage.DB = old
