import subprocess
import sys
from pathlib import Path

subprocess.run([sys.executable, Path(__file__).with_name('test_switch.py'), 'v2'], check=True)
