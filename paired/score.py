"""Local adaptation: require every requested test by name in a clean zero-exit log."""
from pathlib import Path
import json,sys
from swebench.harness.log_parsers import PARSER_REGISTRY
from swebench.harness.grading import _resolve_case
from swebench.types import TestSpec
from swebench import __version__
from probe import items,save
if __name__=='__main__':
    assert __version__=='5.0.2'
    case=items()[sys.argv[1]];folder=Path(sys.argv[2]);raw=(folder/'tests.log').read_bytes()
    spec=TestSpec(**{k:case[k] for k in ('instance_id','image','repo','version','FAIL_TO_PASS','PASS_TO_PASS','log_parser')},eval_script_list=[])
    parsed=PARSER_REGISTRY[spec.log_parser](raw.decode('utf8','replace'),spec)
    statuses={n:parsed.get(_resolve_case(n,parsed),'MISSING') for n in spec.FAIL_TO_PASS+spec.PASS_TO_PASS}
    save(folder/'verdict.json',{'all_pass':bool(spec.FAIL_TO_PASS) and all(s=='PASSED' for s in statuses.values()),'checks':statuses})
