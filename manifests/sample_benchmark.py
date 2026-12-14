"""Execute the two deterministic draws; refuse to replace a changed manifest."""
from pathlib import Path
import sys

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / 'paired'))
    import bootstrap
    bootstrap.sample()
    bootstrap.sample()
    filename = 'assigned_instances.json'
    if (root/'paired'/filename).read_bytes() != (root/'manifests'/filename).read_bytes():
        raise ValueError('Benchmark manifest mirror changed')
