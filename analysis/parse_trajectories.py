"""Run the offline evidence audit and regenerate or check the tables."""
from pathlib import Path
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'paired'))
    from study import main
    main()
