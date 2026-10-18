"""Three-tone alert followed by an offline Windows English voice announcement."""
from functools import lru_cache
import io
import math
import os
from pathlib import Path
import subprocess
import tempfile
import struct
import wave


VOICE_WARNING = ''


@lru_cache(maxsize=1)
def voice_pcm():
    """Create speech once per process; no network, API key, or extra package."""
    global VOICE_WARNING
    # A supplied PCM WAV also allows use on non-Windows machines.
    supplied = Path(__file__).resolve().parent / 'assets' / 'blinds_up.wav'
    try:
        if supplied.exists():
            return read_voice(supplied)
        if os.name != 'nt':
            raise RuntimeError('Automatic English speech requires Windows. Alternatively provide assets/blinds_up.wav (22,050 Hz, mono, 16-bit PCM).')
        with tempfile.TemporaryDirectory(prefix='bupc_voice_') as folder:
            target = Path(folder) / 'blinds_up.wav'
            # Pass the output path through an environment variable, never as code.
            script = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voice = $speaker.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'en-*' } | Select-Object -First 1
    if ($null -eq $voice) { throw 'No English speech voice is installed in Windows.' }
    $speaker.SelectVoice($voice.VoiceInfo.Name)
    $speaker.Rate = -1
    $speaker.Volume = 100
    $format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(22050, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
    $speaker.SetOutputToWaveFile($env:BUPC_VOICE_OUTPUT, $format)
    $speaker.Speak('Blinds up')
} finally { $speaker.Dispose() }
"""
            env = dict(os.environ, BUPC_VOICE_OUTPUT=str(target))
            subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                           env=env, capture_output=True, check=True, timeout=20,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            return read_voice(target)
    except (OSError, ValueError, RuntimeError, wave.Error, EOFError, subprocess.SubprocessError):
        VOICE_WARNING = ('The beeps work, but the English announcement could not be loaded. '
                         'On Windows, install an English text-to-speech voice and restart the app. '
                         'You can also provide assets/blinds_up.wav (22,050 Hz, mono, 16-bit PCM).')
        return b''


def read_voice(path):
    with wave.open(str(path), 'rb') as sound:
        if (sound.getnchannels(), sound.getsampwidth(), sound.getframerate(), sound.getcomptype()) != (1, 2, 22050, 'NONE'):
            raise ValueError('Unsupported speech WAV format')
        pcm = sound.readframes(sound.getnframes())
        if not pcm:
            raise ValueError('Empty speech recording')
        return pcm


def voice_warning():
    return VOICE_WARNING


def level_advanced(previous, tournament_id, level_index):
    """No sound on first load, pause/resume, or navigating backwards."""
    return (previous is not None and previous[0] == tournament_id
            and level_index > previous[1])


@lru_cache(maxsize=32)
def alert_wav(event_id='preview'):
    sample_rate = 22050
    samples = []
    for frequency in (660, 880, 1100):
        count = int(sample_rate * 0.21)
        for i in range(count):
            # Fade each tone to avoid clicks; leave headroom for speakers.
            envelope = min(1, i / 220, (count - 1 - i) / 440)
            samples.append(int(15000 * envelope * math.sin(2 * math.pi * frequency * i / sample_rate)))
        samples.extend([0] * int(sample_rate * 0.05))
    output = io.BytesIO()
    with wave.open(output, 'wb') as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(sample_rate)
        audio.writeframes(struct.pack('<' + 'h' * len(samples), *samples))
        speech = voice_pcm()
        if speech:
            audio.writeframes(b'\x00\x00' * int(sample_rate * 0.25))
            audio.writeframes(speech)
    # A unique, valid RIFF metadata chunk makes each alert a new media source.
    # The same event stays stable across clock refreshes (no repeating beeps).
    metadata = str(event_id).encode('utf-8')
    chunk = b'JUNK' + struct.pack('<I', len(metadata)) + metadata
    if len(metadata) % 2:
        chunk += b'\x00'
    result = output.getvalue() + chunk
    return result[:4] + struct.pack('<I', len(result)-8) + result[8:]
