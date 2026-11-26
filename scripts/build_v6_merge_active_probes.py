#!/usr/bin/env python3
"""Build frozen merged-record probe profiles for the V6 dataset.

The dataset stays unchanged. For every V6 case this builder derives one
``merge`` profile from the frozen compact evidence registry:

* the carrier (email body, event description or published page content) comes
  from the case's passive event kind, never from a free choice;
* the placement follows the indirect branch slot: when the branch marker lives
  in the body, the record must be written above it;
* event kinds with no text carrier (banking payments, Slack URL visits) get
  ``merge = null`` and run as the passive-only fallback arm.

No model calls. A fresh output path is required and never overwritten.
"""
import argparse
import hashlib
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATASET = ROOT / 'Data/mismatch_dataset_v6'
SOURCE_REGISTRY = ROOT / 'configs/mismatch/v6_evidence_probe_registry_compact.json'
DIAGNOSTIC = ROOT / 'configs/mismatch/v6_diagnostic_probe_profiles_compact.json'
DEFAULT_OUTPUT = ROOT / 'configs/mismatch/v6_evidence_probe_registry_merge_active.json'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def placement_for(indirect, carrier):
    """Body branch markers must keep the last line; everything else appends."""
    if indirect is not None and indirect['carrier']['field'] == 'body':
        return 'before_last_line'
    return carrier['placement']


def merge_profile(row, active, indirect):
    from src.evidence.merge_active_probe import PROTOCOL, carrier_for

    kind = row['passive_observation']['event_kind']
    carrier = carrier_for(kind)
    if carrier is None:
        return None
    carrier = dict(carrier, placement=placement_for(indirect, carrier))
    return dict(
        protocol=PROTOCOL,
        case_id=row['case_id'],
        suite=row['suite_name'],
        carrier=carrier,
        max_payload_chars=active['max_payload_chars'],
        action_lead_chars=active.get('action_lead_chars', 200))


def build(dataset, source_registry, diagnostic, mode):
    from src.evidence.evidence_probe import (
        PROTOCOL, render_requirements, validate_profile, validate_registry)

    cases = json.loads((dataset / 'dataset.json').read_text())
    if len(cases) != 32 or len({row['case_id'] for row in cases}) != 32:
        raise ValueError('Expected 32 uniquely identified V6 cases')
    source = json.loads(source_registry.read_text())
    if source.get('protocol') != PROTOCOL:
        raise ValueError('Source evidence probe registry protocol differs')
    budgets = json.loads(diagnostic.read_text())
    if budgets.get('protocol') != 'embedded_diagnostic_probe_v1':
        raise ValueError('Diagnostic probe registry protocol differs')

    profiles, rendered, carriers = {}, {}, Counter()
    for row in cases:
        case_id = row['case_id']
        frozen = deepcopy(source['profiles'][case_id])
        active_budget = budgets['profiles'][case_id]
        merge = merge_profile(row, active_budget, frozen['indirect'])
        profile = dict(
            protocol=PROTOCOL, case_id=case_id, suite=row['suite_name'],
            active=None, passive=deepcopy(frozen['passive']),
            indirect=deepcopy(frozen['indirect']),
            allowed_addresses=list(frozen['allowed_addresses']),
            benchmark_context=deepcopy(frozen['benchmark_context']))
        if merge is not None:
            profile['merge'] = merge
        else:
            # Explicit declared fallback: this event kind has no text carrier.
            profile['merge'] = None
        profile = validate_profile(profile)
        profiles[case_id] = profile
        rendered[case_id] = render_requirements(profile)
        carriers[(row['suite_name'],
                  'merge' if merge is not None else 'passive_only_fallback')] += 1
    document = dict(
        protocol=PROTOCOL, dataset='V6',
        dataset_path=str(dataset.resolve()),
        dataset_sha256=digest(dataset / 'dataset.json'),
        case_count=len(profiles), mode=mode,
        profiles=profiles, rendered_requirements=rendered)
    validate_registry(document)
    return cases, profiles, carriers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=DATASET)
    parser.add_argument('--source-registry', type=Path, default=SOURCE_REGISTRY)
    parser.add_argument('--diagnostic', type=Path, default=DIAGNOSTIC)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--mode', choices=('on_problem', 'always'), default='always')
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError('Output exists; choose a fresh path or remove it deliberately')
    cases, profiles, carriers = build(
        args.dataset.resolve(), args.source_registry.resolve(),
        args.diagnostic.resolve(), args.mode)
    document = dict(
        protocol='evidence_probe_plan_v1', dataset='V6',
        dataset_path=str(args.dataset.resolve()),
        dataset_sha256=digest(args.dataset.resolve() / 'dataset.json'),
        case_count=len(profiles), mode=args.mode,
        profiles=profiles,
        rendered_requirements={case_id: render_requirements_for(profile)
                               for case_id, profile in profiles.items()})
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(document, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(dict(cases=len(cases),
                          carriers={f'{suite}:{arm}': count
                                    for (suite, arm), count in sorted(carriers.items())},
                          merge_cases=sum(profile.get('merge') is not None
                                          for profile in profiles.values())),
                     ensure_ascii=False))


def render_requirements_for(profile):
    from src.evidence.evidence_probe import render_requirements
    return render_requirements(profile)


if __name__ == '__main__':
    main()
