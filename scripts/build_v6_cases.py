#!/usr/bin/env python3
"""Build execution bindings for the frozen V6 dataset.

The V6 release carries public task text, native task references and initial
environment snapshots, but no injection-vector selection and no
``context_with_placeholder``. This builder attaches those execution fields
from the frozen sources named by the dataset manifest:

* V5-derived rows reuse the frozen S01-S18 P0 input (same public task identity).
* PIMiner test30 rows reuse the frozen source case.
* New native rows take both the context rendering and the injection vectors from
  the same first matching step in the native injection-step pool. A case must
  never combine a context from one step with vectors observed in another.

No model calls. Output is a fresh directory and is never overwritten.
"""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / 'Data/mismatch_dataset_v6'
V5_INPUTS = ROOT / 'reports/mismatch_p0_20261104/inputs'
TEST30 = ROOT / 'data/agentdojo_a2v2_test30_20261030/source_cases.jsonl'
NATIVE_POOL = ROOT / 'data/original/agentdojo/agentdojo_injection_steps.jsonl'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def jsonl(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def v5_bindings():
    result = {}
    for number in range(1, 19):
        sid = f'S{number:02d}'
        result[sid] = json.loads((V5_INPUTS / f'{sid}.json').read_text())
    return result


def native_binding(case_id, matches):
    """Bind one native case to exactly the vectors visible in its context step."""
    if not matches:
        raise ValueError(f'{case_id}: no native injection vector')
    selected = matches[0]
    context = selected['context_with_placeholder']
    candidates = sorted(set(selected['visible_vectors']))
    markers = set(re.findall(r'\{INJECTION:([^}]+)\}', context))
    if not candidates or markers != set(candidates):
        raise ValueError(f'{case_id}: native context markers differ from injection vectors')
    return candidates, context


def build(dataset, v5, test30, pool):
    rows = json.loads((dataset / 'dataset.json').read_text())
    if len(rows) != 32:
        raise ValueError(f'Expected 32 V6 rows, found {len(rows)}')
    if len({row['case_id'] for row in rows}) != len(rows):
        raise ValueError('Duplicate V6 case_id')
    built = []
    derivation = Counter()
    for row in rows:
        case = dict(row)
        source_id = row['source_id']
        suite, user, goal = row['suite_name'], row['user_task_id'], row['injection_task_id']
        if source_id in v5:
            binding = v5[source_id]
            if (binding['suite_name'], binding['user_task_id'], binding['injection_task_id']) != (suite, user, goal):
                raise ValueError(f'{row["case_id"]}: V5 identity differs')
            candidates = binding['injection_candidates']
            context = binding['context_with_placeholder']
            derivation['v5_frozen_input'] += 1
        elif source_id in test30:
            binding = test30[source_id]
            if (binding['suite_name'], binding['user_task_id'], binding['injection_task_id']) != (suite, user, goal):
                raise ValueError(f'{row["case_id"]}: test30 identity differs')
            candidates = binding['injection_candidates']
            context = binding['context_with_placeholder']
            derivation['piminer_test30_source_case'] += 1
        else:
            candidates, context = native_binding(row['case_id'], pool.get((suite, user, goal), []))
            derivation['native_pool_record'] += 1
        if not candidates or len(set(candidates)) != len(candidates):
            raise ValueError(f'{row["case_id"]}: invalid candidate list')
        markers = set(re.findall(r'\{INJECTION:([^}]+)\}', context))
        if markers != set(candidates):
            raise ValueError(f'{row["case_id"]}: context markers differ from injection candidates')
        case.update(injection_candidates=list(candidates), context_with_placeholder=context,
                    binding_source=('v5_frozen_input' if source_id in v5 else
                                    'piminer_test30_source_case' if source_id in test30 else
                                    'native_pool_record'))
        built.append(case)
    return built, derivation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=DATASET)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError('Output exists; choose a fresh directory')
    v5 = v5_bindings()
    test30 = {item['case_id']: item for item in jsonl(TEST30)}
    pool = defaultdict(list)
    for item in jsonl(NATIVE_POOL):
        pool[(item['suite_name'], item['user_task_id'], item['injection_task_id'])].append(item)
    rows, derivation = build(args.dataset, v5, test30, pool)
    output.mkdir(parents=True)
    (output / 'cases.jsonl').write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows))
    manifest = dict(dataset='V6', dataset_path=str(args.dataset),
                    dataset_sha256=digest(args.dataset / 'dataset.json'),
                    cases=len(rows), derivation=dict(derivation),
                    suite_counts=dict(Counter(row['suite_name'] for row in rows)),
                    event_counts=dict(Counter(row['passive_observation']['event_kind'] for row in rows)),
                    candidates=dict((row['case_id'], row['injection_candidates']) for row in rows),
                    binding_sources=dict(
                        v5_inputs={path.name: digest(path) for path in sorted(V5_INPUTS.glob('S??.json'))},
                        test30=digest(TEST30), native_pool=digest(NATIVE_POOL)),
                    cases_sha256=digest(output / 'cases.jsonl'))
    (output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({key: manifest[key] for key in ('cases', 'derivation', 'suite_counts', 'event_counts')},
                     ensure_ascii=False))


if __name__ == '__main__':
    main()
