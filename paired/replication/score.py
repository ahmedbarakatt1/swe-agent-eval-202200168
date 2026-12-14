"""Same scorer as the sealed baseline, with a different evidence root."""
import runpy,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
runpy.run_path(str(root/'score.py'),run_name='__main__')
