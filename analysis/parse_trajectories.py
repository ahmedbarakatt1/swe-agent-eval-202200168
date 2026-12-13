"""Offline diagnostic replay of the saved SW403 data. No inference or regrading.

Read the episode index, check the recovered run summaries against it and preserve
missing observations as missing. Run with Python 3.12, no additional dependencies.
"""
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / 'results'
RAW = RESULTS / 'kaggle-v1'
OUT = ROOT / 'analysis'
ARMS = {'base_arm': 'baseline', 'middle_arm': 'intervention'}


def load(path):
    return json.loads(path.read_bytes())


def relative(path):
    return path.relative_to(ROOT).as_posix() if path else ''


def verify_files():
    files = load(RAW / 'manifest.json')['files']
    for name, item in files.items():
        path = (ROOT / name).resolve()
        if not path.is_relative_to(RESULTS) or hashlib.sha256(path.read_bytes()).hexdigest() != item['sha256']:
            raise ValueError(f'Changed or invalid evidence: {name}')
    return set(files)


def directories(run, inst):
    if any(not re.fullmatch(r'[A-Za-z0-9_-]+', x) for x in (run, inst)):
        raise ValueError('Unsafe identifier')
    return [RESULTS / phase / run / inst for phase in ('baseline','intervention','trajectories')]


def find_trajectory(run_id, inst):
    for name in ('trajectory.jsonl', 'trajectory.head_tail.txt'):
        paths = [d / name for d in directories(run_id, inst) if (d / name).is_file()]
        if len(paths) > 1:
            raise ValueError(f'Ambiguous recording: {paths}')
        if paths:
            return paths[0], name
    return None, None


def inspect_trace(path, expected=None):
    events, malformed, ids = [], [], set()
    flags = []
    if path:
        if path.name.endswith('head_tail.txt'):
            flags.append('excerpt')
        if expected is not None and path.stat().st_size != expected:
            flags.append('size_mismatch')
        for n, line in enumerate(path.read_bytes().splitlines(), 1):
            if not line.lstrip().startswith(b'{'):
                continue  # CLI preamble and human-readable footer
            try:
                event = json.loads(line)
            except (ValueError, UnicodeError):
                malformed.append(str(n))
                continue
            if not isinstance(event, dict) or not isinstance(event.get('kind'), str):
                continue
            uid = event.get('id')
            if uid and uid in ids:
                raise ValueError(f'Duplicate event in {path}:{n}')
            ids.add(uid)
            events.append((n, event))
        if malformed:
            flags.append('invalid_json')
        if not events:
            flags.append('no_events')
    else:
        flags.append('not_recorded_here')
    counts = Counter(e['kind'] for _,e in events)
    actions = {e['id']:e for _,e in events if e['kind']=='ActionEvent' and e.get('id')}
    observations = [e for _,e in events if e['kind']=='ObservationEvent']
    pairs = {e['action_id'] for e in observations if e.get('action_id') in actions and
             e.get('tool_call_id') == actions[e['action_id']].get('tool_call_id')}
    errors = [(n, str(e.get('detail') or e.get('error') or '')) for n,e in events
              if e['kind'] in ('AgentErrorEvent','ConversationErrorEvent')]
    return dict(trajectory_file=relative(path) if path and path.is_relative_to(ROOT) else '',
                coverage=';'.join(flags) or 'recorded', invalid_json_lines=';'.join(malformed),
                steps=None if flags else counts['ActionEvent'],
                observed_actions=counts['ActionEvent'] if events else None,
                observations=len(observations) if events else None,
                matched_actions=len(pairs) if events else None,
                error_lines=';'.join(str(n) for n,_ in errors),
                agent_messages=sum(e['kind']=='MessageEvent' and e.get('source')=='agent'
                                   for _,e in events) if events else None,
                thinking_error=any('does not support thinking' in msg for _,msg in errors) if events else None,
                validation_errors=sum('Failed to provide security_risk' in msg for _,msg in errors) if events else None,
                prompt_tokens=None, completion_tokens=None)


def parse_trajectory(path):
    info = inspect_trace(Path(path) if path else None)
    return info['steps'], info['prompt_tokens'], info['completion_tokens']


def classify(ep, post_log, steps):
    if ep.get('resolved'):
        return '', ''
    if ep.get('thinking_error'):
        return 'unsupported_thinking', 'ConversationErrorEvent: model does not support thinking'
    if ep.get('agent_exit') == 124:
        return 'agent_timeout', 'Agent exit 124; budget reached, not a natural finish'
    if ep.get('status') == 'patch_apply_failed':
        return 'patch_apply_failed', 'Patch application failed; malformed syntax is not established by status alone'
    if ep.get('patch_bytes') is None:
        return 'unknown_patch', 'No patch size reported'
    if ep['patch_bytes'] == 0:
        if ep.get('post_test_exit') == 0:
            return 'inconsistent_no_diff', 'Passing post-test without a captured source patch; do not credit'
        if ep.get('validation_errors'):
            return 'tool_validation_no_diff', 'Missing security_risk on tool request(s); no captured diff. Causality unproven.'
        return 'no_patch_produced', f'Empty captured diff; recorded actions: {steps if steps is not None else "unknown"}'
    if 'SyntaxError' in post_log:
        return 'syntax_error', 'Post-test output contains SyntaxError'
    if re.search(r'ImportError|ModuleNotFoundError|error during collection',post_log):
        return 'collection_error', 'Post-test output contains collection or import error'
    if re.search(r'\b[1-9]\d* failed',post_log):
        return 'tests_failed', 'Tests still fail after application'
    return 'unclassified','Insufficient diagnostic evidence'


def check_record(ep, original):
    for key in ('resolved','patch_bytes','trajectory_bytes','agent_seconds','pre_test_exit','post_test_exit','status'):
        if key not in ep or key not in original or ep[key] != original[key]:
            raise ValueError(f'Conflicting episode {ep.get("instance_id")}: {key}')


def usage_rows(records):
    done = [x for x in records if x['phase']=='done']
    if not done or len(done) != sum(x['phase']=='recv' for x in records) or len(records)!=2*len(done):
        raise ValueError('Incomplete shim log')
    keys = ('prompt_tokens','completion_tokens','total_tokens')
    for row in done:
        if row.get('http_status')!=200 or any(type(row.get(k)) is not int or row[k]<0 for k in keys):
            raise ValueError('Missing usage or unsuccessful response')
        if row['prompt_tokens']+row['completion_tokens']!=row['total_tokens']:
            raise ValueError('Inconsistent request totals')
    return dict(arm='middle_arm', requests=len(done), converted=sum(bool(x.get('converted')) for x in done),
                **{k:sum(x[k] for x in done) for k in keys})


def arm_usage():
    return usage_rows([json.loads(line) for line in (RAW/'shim_log.jsonl').read_bytes().splitlines()])


def analyze():
    verified = verify_files()
    tasks = {t['id']:t for t in load(ROOT/'manifests/live_repo_manifest.json')['tasks']}
    originals = {}
    for run, phase in ARMS.items():
        summary = RESULTS/phase/run/'summary.json'
        data = load(summary)
        if relative(summary) not in verified or data['run_id']!=run or len(data['results'])!=len(tasks):
            raise ValueError(f'Bad run inventory: {run}')
        for record in data['results']:
            inst = record['id']
            if record['base_commit']!=tasks[inst]['base_commit'] or (run,inst) in originals:
                raise ValueError(f'Bad task identity: {run}/{inst}')
            originals[run,inst] = record
    rows, failures, seen = [], [], set()
    for ep in load(RESULTS/'episodes.json'):
        run, inst = ep['run_id'], ep['instance_id']
        if (run,inst) in seen or type(ep.get('resolved')) is not bool:
            raise ValueError(f'Duplicate or unscored row: {run}/{inst}')
        seen.add((run,inst))
        dirs = directories(run,inst)
        folder = next((d for d in dirs[:2] if d.is_dir()),dirs[0])
        path,_ = find_trajectory(run,inst)
        patch, post = folder/'candidate.patch', folder/'post_test.log'
        summary = RESULTS/'summaries'/f'{run}.json'
        original = {}
        if run in ARMS:
            original = originals[run,inst]
            check_record(ep,original)
            summary = folder.parent/'summary.json'
            if folder.parent.parent.name!=ARMS[run] or path!=folder/'trajectory.jsonl':
                raise ValueError(f'Unexpected artifact layout: {run}/{inst}')
            if any(relative(x) not in verified for x in (path,patch,post,folder/'pre_test.log',RAW/'shim_log.jsonl')):
                raise ValueError('Unverified raw evidence')
            if patch.stat().st_size!=original['patch_bytes'] or path.stat().st_size!=original['trajectory_bytes']:
                raise ValueError('Artifact size mismatch')
        post_text = post.read_text(encoding='utf8') if post.exists() else ''
        if not post_text and summary.exists():
            post_text = next((r.get('post_test_tail') or '' for r in load(summary)['results']
                              if (r.get('id') or r.get('instance_id'))==inst),'')
        row = {k:ep.get(k) for k in ('run_id','instance_id','scaffold','resolved','status','pre_test_exit',
               'post_test_exit','diff_bytes','patch_bytes','apply_method','agent_seconds','llm_seconds','trajectory_bytes')}
        row.update(inspect_trace(path, ep.get('trajectory_bytes')))
        if original and row['coverage'] != 'recorded':
            raise ValueError(f'Incomplete arm recording: {run}/{inst}')
        row.update(agent_exit=original.get('agent_exit'),candidate_patch_file_bytes=patch.stat().st_size if patch.exists() else None,
                   source=relative(summary) if original else ep.get('source'))
        cause, evidence = classify(row,post_text,row['steps'])
        row['failure_class'] = cause
        rows.append(row)
        if cause:
            artifact = path or (post if post.exists() else summary)
            if cause in ('agent_timeout','inconsistent_no_diff'):
                artifact = summary
            failures.append(dict(run_id=run,instance_id=inst,failure_class=cause,evidence=evidence,
                                 artifact=relative(artifact),trajectory_file=relative(path),error_lines=row['error_lines'],
                                 patch_bytes=row['patch_bytes'],post_test_exit=row['post_test_exit']))
    if set(originals)-seen:
        raise ValueError('Index omits recorded arm episodes')
    return rows, failures


def write_csv(name,rows):
    with (OUT/name).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def main():
    rows, failures = analyze()
    usage = arm_usage()
    write_csv('metrics.csv',rows)
    write_csv('failure_taxonomy.csv',failures)
    write_csv('middleware_usage.csv',[usage])
    print('Evidence coverage:',Counter(r['coverage'] for r in rows))
    print('Recorded outcomes, not independent regrading:')
    for arm in ARMS:
        group = [r for r in rows if r['run_id']==arm]
        print(arm, 'resolved',sum(r['resolved'] for r in group),'/',len(group),
              'mean agent seconds',mean(r['agent_seconds'] for r in group),
              'observed actions',sum(r['observed_actions'] for r in group),
              'matched actions',sum(r['matched_actions'] for r in group))
    print(usage)


if __name__=='__main__':
    main()
