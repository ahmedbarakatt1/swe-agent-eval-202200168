"""Serial entry point. Work only in the dedicated reproduction copy (see paired/REPRODUCE.md)."""
import argparse
from pathlib import Path
import subprocess
import sys

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=('baseline','intervention','corrected'))
    phase = parser.parse_args().phase
    args = ['replicate.py','--run'] if phase == 'corrected' else ['queue_runs.py',phase]
    subprocess.run([sys.executable,'-B','-X','utf8',*args],
                   cwd=Path(__file__).resolve().parents[1]/'paired',check=True)
