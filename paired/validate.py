"""Read-only, stdlib-only audit of paired/run_eval.py evidence.

No experiment modules are imported. Trust anchors are the frozen local inputs
and Lite controls, not predictions. This checks recorded verdicts and exits;
it does not re-execute patches, the parser, Docker or a model. --partial allows
absent completion markers, never corrupt completed records or plan violations.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import shlex

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / 'results'
PHASES = ('baseline', 'intervention')
CONTEXTS = (24576, 32768)
SYSTEM = '2f829c814a41162e146c574cca671abaa9cec08c1dd2db7cd7bcddb23460a4cd'
FIXED = {
    'assigned_instances.json': '31c3de15dc7e92d4072f4cd56fd0b124c479d5b5b2a2cce0030c40d7a8ab23d5',
    'live_repo_manifest.json': '6f6fb99e190788e75038188ca0bae001d73dff501dcc74822f7110918aafff24',
    'pins.json': 'b80073dfd2ed75c8a878c5398824afb6b828ebf8f18eb6009094aafbf8c381f2',
    'instruct-models.json': '1288b6a44cd698c1ae41fee103bca2108957f06de6998ee0659e16ec0abeb0a5',
    'Modelfile.instruct': 'd1c2035763c09b5d856a5e4c257b25140912711c6323e39f7a8e08a2bd1bf018',
    'Modelfile.instruct.32k': '45879dbc5f74fb59f2186eb7a70113546f2d30682f7ed3218a6dfae557ad234d',
    'run_eval.py': '72f553088a51f6497c7685f4c16efd5633ed12f75758fbb319574980339d1f78',
    'lab.py': '3274e7f39c9f49d2168ad50dc98e297757bf338a1781ca73774508c483664f40',
    'score.py': '4289d54303f57dc529c731d0ff5b6c5d64990c9b73f4291cc8a3e5f067d33e7b',
}
# SHA256 of base/input.json + known/parsed.json + comparison.json, in that order.
LITE = {
    'django__django-14672': 'bebaff75e4c03eaa290a837628f14819afb306ce8854f4a13af728719670f9d2',
    'mwaskom__seaborn-3190': '39dce32545ad77e2df9ecc1979684712a4633323e933e85936fb645c252bb90b',
    'sphinx-doc__sphinx-10451': '3641f8ddffa7ad608304c4813c754a04a90439986a0ca333b523de96e4a50949',
    'sympy__sympy-21171': '7f456fe2ee2bc78943434cd66502a49a5291252edd2ef625d6789397d4852e67',
}
ERRORS = (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(items):
    result = dict(items)
    require(len(result) == len(items), 'duplicate JSON key')
    return result


def decode(data):
    def invalid(value):
        raise ValueError('non-finite number: ' + value)
    return json.loads(data, object_pairs_hook=unique, parse_constant=invalid)


def read(path):
    require(path.resolve().is_relative_to(ROOT), f'outside study: {path}')
    return path.read_bytes()


def fields(record, **expected):
    for name, value in expected.items():
        require(type(record[name]) is type(value) and record[name] == value, f'{name} mismatch')


def positive(value, label):
    require(type(value) in (int, float) and math.isfinite(value) and value > 0, f'invalid {label}')


def inputs():
    data = {}
    for name, expected in FIXED.items():
        raw = read(ROOT / name)
        require(sha(raw) == expected, 'fixed input changed: ' + name)
        if name.endswith('.json'):
            data[name] = decode(raw)
    models = {ctx: next(m for m in data['instruct-models.json']
                        if m['name'] == f'sw403-instruct-{ctx}:latest') for ctx in CONTEXTS}
    lite = data['assigned_instances.json']
    rows = {}
    for row in lite['instances']:
        key = row['instance_id']
        folder = ROOT / 'controls' / key
        raw = [read(folder / f) for f in ('base/input.json', 'known/parsed.json', 'comparison.json')]
        require(sha(b''.join(raw)) == LITE[key], f'Lite reference changed: {key}')
        meta, parsed, comparison = map(decode, raw)
        fields(meta, control=True, mode='base', instance=key, base=row['base_commit'],
               dataset_sha256=lite['sha256'])
        require(meta['ref'].endswith('@' + data['pins.json'][key]), f'image ref: {key}')
        # For these four frozen controls the passing reference IDs exactly cover
        # targets and preservation tests. Exclude Django's unrelated skips.
        checks = {name for name, status in parsed.items() if status == 'PASSED'}
        targets = comparison['targets_known']['PASSED']
        require(targets and len(checks) == targets + comparison['guards_known'].get('PASSED', 0),
                f'Lite check inventory: {key}')
        rows[key] = dict(row, checks=checks, command=meta['command'], image=meta['image_id'],
                         test_patch_sha256=meta['test_sha256'])
    for row in data['live_repo_manifest.json']['instances']:
        path = shlex.split(row['test_command'])[3]
        rows[row['instance_id']] = dict(row, command='python -m pytest -q -rA --color=no --tb=short ' + path)
    require(len(rows) == 8, 'eight unique issues required')
    return rows, models


def plan(rows):
    keys = list(rows)
    return [(phase, ctx, key) for phase in PHASES for lite, live in zip(keys[:4], keys[4:])
            for key, order in ((lite, CONTEXTS), (live, CONTEXTS[::-1])) for ctx in order]


def check_model(model, ctx, models):
    pin = models[ctx]
    fields(model, name=pin['name'], model=pin['name'], digest=pin['digest'], context_length=ctx)


def check_usage(usage, name, ctx):
    fields(usage, model_name=name)
    turns, latencies = usage['token_usages'], usage['response_latencies']
    require(isinstance(turns, list) and 1 <= len(turns) <= 6 and len(turns) == len(latencies),
            'missing or inconsistent SDK calls')
    totals = dict.fromkeys(('prompt_tokens', 'completion_tokens', 'cache_read_tokens',
                            'cache_write_tokens', 'reasoning_tokens'), 0)
    ids = set()
    for turn, latency in zip(turns, latencies):
        rid = turn['response_id']
        require(type(rid) is str and rid and rid not in ids, 'invalid or duplicate response ID')
        ids.add(rid)
        fields(latency, model=name, response_id=rid)
        positive(latency['latency'], 'latency')
        for key in totals:
            require(type(turn[key]) is int and turn[key] >= 0, 'invalid ' + key)
            totals[key] += turn[key]
        count = turn['prompt_tokens'] + turn['completion_tokens']
        require(turn['prompt_tokens'] > 0 and count <= ctx, 'invalid token count')
        fields(turn, model=name, context_window=ctx - 256, per_turn_token=count)
    fields(usage['accumulated_token_usage'], model=name, context_window=ctx - 256,
           per_turn_token=turns[-1]['per_turn_token'], **totals)
    return ids


def check_grade(grade, case, patch, files):
    fields(grade, control=False, command=case['command'], test_sha256=case['test_patch_sha256'],
           patch_sha256=sha(patch), candidate_bytes=len(patch))
    require(('apply.log' in files) == bool(patch), 'apply evidence mismatch')
    tested = {'exit', 'import_exit', 'seconds', 'tests_sha256'}
    if grade['status'] in ('source policy', 'file mode policy', 'apply rejected'):
        require(patch and not tested.intersection(grade) and set(files) == {'apply.log'},
                'rejected patch with inconsistent grading evidence')
        fields(grade, resolved=False)
        return
    fields(grade, status='tested' if patch else 'empty patch; tested base')
    positive(grade['seconds'], 'grader seconds')
    for name in ('exit', 'import_exit'):
        require(type(grade.get(name)) is int and 0 <= grade[name] <= 255, 'invalid ' + name)
    require('tests.log' in files and 'import.log' in files, 'missing test or import log')
    log = files['tests.log']
    fields(grade, tests_sha256=sha(log))
    if grade['import_exit'] == 0:
        prefix = b'/work/' + case['repo'].split('/')[-1].encode() + b'/'
        require(any(line.startswith(prefix) for line in files['import.log'].splitlines()),
                'import exit contradicts log')
    eligible = bool(patch) and grade['exit'] == grade['import_exit'] == 0
    lite = 'checks' in case
    require(('verdict.json' in files) == (eligible and lite), 'missing or unexpected Lite verdict')
    if eligible and lite:
        verdict = decode(files['verdict.json'])
        checks = verdict['checks']
        require(isinstance(checks, dict) and checks and set(checks) == case['checks'], 'Lite test IDs')
        require(all(isinstance(s, str) and s for s in checks.values()), 'invalid Lite test status')
        eligible = all(s == 'PASSED' for s in checks.values())
        fields(verdict, all_pass=eligible)
    elif eligible:
        eligible = bool(re.search(rb'\b[1-9]\d* passed', log[-500:]))
    fields(grade, resolved=eligible)


def check_events(events, record, row, ids):
    fields(events[0], kind='SystemPromptEvent')
    require(sha(events[0]['system_prompt']['text'].encode()) == SYSTEM, 'system prompt event')
    users = [e for e in events if e['source'] == 'user']
    require(users and users[0] is events[1], 'expected initial issue message')
    # OpenHands records parser feedback under the user role. Do not permit arbitrary follow-ups.
    for event in users[1:]:
        fields(event, kind='MessageEvent', sender=None, llm_response_id=None, extended_content=[])
        fields(event['llm_message'], role='user', tool_calls=None, content=[{
            'type': 'text', 'cache_prompt': False,
            'text': "Missing required parameters for function 'shell': {'command'}",
        }])
    message = users[0]['llm_message']
    require(message['role'] == 'user' and len(message['content']) == 1 and
            message['content'][0]['text'] == row['problem_statement'], 'issue message mismatch')
    actions = {e['id']: e for e in events if e['kind'] == 'ActionEvent'}
    observations = [e for e in events if e['kind'] == 'ObservationEvent']
    fields(record, actions=len(actions), observations=len(observations))
    require(len({e['id'] for e in events}) == len(events), 'duplicate event ID')
    seen = set()
    for event in observations:
        action = event['action_id']
        require(action in actions and action not in seen, 'unmatched observation')
        fields(event, tool_call_id=actions[action]['tool_call_id'], tool_name=actions[action]['tool_name'])
        seen.add(action)
    require(all(e.get('llm_response_id') in ids for e in actions.values()), 'untracked action response')
    require(all(not e.get('llm_response_id') or e['llm_response_id'] in ids for e in events),
            'untracked event response')
    if any(e.get('code') == 'MaxIterationsReached' for e in events):
        require(record['status'].endswith('.ERROR'), 'iteration limit mislabeled')


def episode(folder, cell, row, models):
    phase, ctx, key = cell
    config, agent, complete = [decode(read(folder / (f + '.json'))) for f in ('config', 'agent', 'complete')]
    grade = complete.pop('grade')
    require(complete == agent and 'grade' not in agent, 'complete.json disagrees with agent.json')
    fields(agent, **config)
    fields(config, phase=phase, context=ctx, key=key, base=row['base_commit'], temperature=0,
           seed=42, turns=6, max_output=256, native_tools=False, runner_sha=FIXED['run_eval.py'],
           system_sha=SYSTEM, prompt_sha=sha(row['problem_statement'].encode()))
    require(config['python'].startswith('3.12.13 ') and config['ollama']['version'] and
            all(config['versions'][k] for k in ('openhands-sdk', 'litellm')), 'runtime versions')
    require(re.fullmatch('sha256:[0-9a-f]{64}', config['image']), 'image ID')
    if 'image' in row:
        fields(config, image=row['image'])
    for model in (config['model'], agent['after']):
        check_model(model, ctx, models)
    positive(agent['started'], 'start')
    positive(agent['agent_seconds'], 'agent seconds')
    status = agent['status']
    require(type(status) is str and status, 'missing status')
    if not status.startswith('ConversationExecutionStatus.'):
        require(status.encode() in read(folder / 'exception.txt'), 'missing exception record')
    usage = decode(read(folder / 'usage.json'))
    ids = check_usage(usage, 'openai/' + models[ctx]['name'], ctx)
    events = [decode(line) for line in read(folder / 'events.jsonl').splitlines()]
    check_events(events, agent, row, ids)
    grader = folder / 'grader'
    files = {f.name: read(f) for f in grader.iterdir()}
    check_grade(grade, row, read(folder / 'candidate.patch'), files)
    peak = max(t['completion_tokens'] for t in usage['token_usages'])
    return agent, ids, peak


def audit():
    rows, models = inputs()
    cells = plan(rows)
    paths = {f'{phase}/{ctx}/{key}': cell for cell in cells for phase, ctx, key in [cell]}
    report = dict(expected=len(paths), valid=0, missing=[], incomplete=[], invalid=[], warnings=[])
    invalid = report['invalid']
    for folder in RESULTS.glob('*/*/*'):
        label = folder.relative_to(RESULTS).as_posix()
        if label not in paths:
            invalid.append('unexpected result: ' + label)
    seen, images = set(), {}
    runtime = None
    end = 0
    for label, cell in paths.items():
        phase, _, key = cell
        folder = RESULTS / label
        if not (folder / 'complete.json').is_file():
            report['missing'].append(label)
            if folder.exists():
                report['incomplete'].append(label)
            continue
        try:
            agent, ids, peak = episode(folder, cell, rows[key], models)
            if peak > agent['max_output']:
                report['warnings'].append(f'{label}: SDK completion peak {peak} > configured 256')
            if phase == 'intervention':
                require(not any(p.startswith('baseline/') for p in report['missing']),
                        'intervention without complete baseline')
            require(agent['started'] >= end - 0.1, 'out of plan order or overlapping episodes')
            end = agent['started'] + agent['agent_seconds']
            require(not seen.intersection(ids), 'reused response IDs')
            seen.update(ids)
            env = [agent[k] for k in ('python', 'ollama', 'versions')]
            runtime = runtime or env
            require(runtime == env, 'runtime differs across episodes')
            image = images.setdefault(rows[key]['repo'], agent['image'])
            require(image == agent['image'], 'image differs across matched episodes')
            report['valid'] += 1
        except ERRORS as exc:
            invalid.append(f'{label}: {exc}')
    return report


def accept(report, partial):
    return not report['invalid'] and (partial or not report['missing'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--partial', action='store_true', help='allow missing markers; still list every gap')
    args = parser.parse_args()
    try:
        report = audit()
    except ERRORS as exc:
        print(json.dumps({'invalid': [f'inputs or inventory: {exc}']}))
        return 1
    print(json.dumps(report, indent=2))
    return 0 if accept(report, args.partial) else 1


if __name__ == '__main__':
    raise SystemExit(main())
