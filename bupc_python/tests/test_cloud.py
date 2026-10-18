"""Deployment guards and portable audio; no real cloud credentials required."""
import io
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import wave
from streamlit.testing.v1 import AppTest
import storage
import storage_postgres
import sounds

ROOT = Path(__file__).resolve().parents[1]


class CloudTests(unittest.TestCase):
    def tearDown(self):
        sys.modules['storage'] = storage

    def test_missing_settings_stop_before_database_access(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(storage_postgres, 'current') as read:
            app = AppTest.from_file(str(ROOT/'cloud_app.py')).run()
            self.assertFalse(app.exception)
            self.assertTrue(app.error)
            read.assert_not_called()

    def test_online_access_gate_also_protects_projector_view(self):
        secrets = {'BUPC_DATABASE_URL': 'postgresql://unused',
                   'BUPC_ADMIN_PASSWORD': 'test-admin', 'BUPC_ACCESS_PASSWORD': 'test-access'}
        with patch.dict(os.environ, secrets), patch.object(storage_postgres, 'current', return_value=None):
            app = AppTest.from_file(str(ROOT/'cloud_app.py'))
            app.query_params['view'] = 'display'
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(app.text_input[0].label, 'Kiosk access password')
            app.text_input[0].input('wrong')
            app.button[0].click().run()
            self.assertTrue(app.error)
            app.text_input[0].input('test-access')
            app.button[0].click().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.session_state.access_granted)
            self.assertTrue(app.info)

    def test_packaged_voice_works_without_windows(self):
        sounds.voice_pcm.cache_clear()
        with patch('sounds.subprocess.run', side_effect=AssertionError('No system speech needed')):
            self.assertGreater(len(sounds.voice_pcm()), 1000)
            with wave.open(io.BytesIO(sounds.alert_wav('cloud_test'))) as audio:
                self.assertEqual(audio.getframerate(), 22050)
                self.assertGreater(audio.getnframes(), 22050)
