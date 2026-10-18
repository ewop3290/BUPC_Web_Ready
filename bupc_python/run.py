"""Start the kiosk with the Python environment running this file."""
from pathlib import Path
import subprocess
import sys

if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    try:
        code = subprocess.call(
            [sys.executable, '-m', 'streamlit', 'run', str(root / 'app.py'), '--server.address', 'localhost'], cwd=root
        )
    except KeyboardInterrupt:
        code = 0
    raise SystemExit(code)
