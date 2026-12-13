"""Local unscored checks, stricter than accepting a test process exit code alone."""
from collections import Counter


def assess(targets, guards, base, fixed, base_rc, fixed_rc):
    def group(ids, statuses):
        return {name:statuses.get(name, 'MISSING') for name in ids}

    before, after = group(targets, base), group(targets, fixed)
    old, new = group(guards, base), group(guards, fixed)
    failures = {k:v for k,v in before.items() if v == 'FAILED'}
    accepted = (base_rc == 1 and fixed_rc == 0 and bool(targets) and len(failures)==len(targets)
                and all(v == 'PASSED' for v in (*after.values(), *old.values(), *new.values())))
    state = 'verified' if accepted else 'review_required'
    if base_rc not in (0,1) or fixed_rc not in (0,1):state='inconclusive_exit'
    return dict(accepted=accepted, status=state, base_rc=base_rc, known_rc=fixed_rc,
                targets_base=Counter(before.values()),targets_known=Counter(after.values()),
                guards_base=Counter(old.values()), guards_known=Counter(new.values()),
                witnessed=failures,missing_at_base=[k for k,v in before.items() if v=='MISSING'],
                unresolved=[k for k,v in after.items() if v!='PASSED'],
                unstable_guards=[k for k in guards if old[k]!='PASSED' or new[k]!='PASSED'])
