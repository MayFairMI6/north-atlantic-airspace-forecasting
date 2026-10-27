"""Fail closed on known source leakage; readiness remains separate from validity."""
import argparse
import json
from pathlib import Path

FORMAL = {'train', 'validation', 'test'}


def check_manifest(manifest, require_core_ready=False, require_external_ready=False):
    errors = []
    seen_ids = set()
    groups = {}
    identities = {}
    counts = {name: 0 for name in FORMAL}
    external = []
    for source in manifest['sources']:
        sid = source['source_id']
        assignment = source['assignment']
        if sid in seen_ids:
            errors.append(f'duplicate source_id: {sid}')
        seen_ids.add(sid)
        if assignment not in FORMAL | {'development', 'external_reserved', 'excluded'}:
            errors.append(f'{sid}: unknown assignment {assignment}')
        for key, registry in [('source_group', groups), ('content_identity', identities)]:
            value = source.get(key)
            if not value:
                errors.append(f'{sid}: missing {key}')
                continue
            registry.setdefault(value, set()).add(assignment)
        if assignment in FORMAL:
            counts[assignment] += 1
            if not source.get('group_verified') or not source.get('independence_evidence'):
                errors.append(f'{sid}: formal split requires verified source provenance')
            if not source.get('labels_frozen'):
                errors.append(f'{sid}: formal labels are not frozen')
            if source.get('development_exposed') and assignment != 'train':
                errors.append(f'{sid}: development-exposed source cannot be validation/test')
        if assignment == 'external_reserved':
            external.append(source)
            if source.get('development_exposed') or source.get('model_evaluated'):
                errors.append(f'{sid}: reserved external source has development/model exposure')
            if require_external_ready and not all(source.get(k) for k in
                    ('group_verified', 'labels_frozen', 'policy_frozen')):
                errors.append(f'{sid}: external evaluation requires frozen labels and policy')
    # Development includes inspected/tuned episodes: sharing it with a formal
    # holdout invalidates the holdout even if the file names differ.
    for registry in (groups, identities):
        for value, assignments in registry.items():
            if len(assignments & FORMAL) > 1:
                errors.append(f'{value}: source crosses formal splits')
            if assignments & {'validation', 'test'} and 'development' in assignments:
                errors.append(f'{value}: development source overlaps formal holdout')
            if 'external_reserved' in assignments and assignments & (FORMAL | {'development'}):
                errors.append(f'{value}: reserved external source overlaps development/core')
    if require_core_ready:
        for name, count in counts.items():
            if not count:
                errors.append(f'core {name} has no eligible source group')
    if require_external_ready and not external:
        errors.append('no external sources reserved')
    return errors


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--require-core-ready', action='store_true')
    parser.add_argument('--require-external-ready', action='store_true')
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    errors = check_manifest(manifest, args.require_core_ready, args.require_external_ready)
    print(json.dumps({'valid': not errors, 'errors': errors,
                      'scope': 'source eligibility only; not episode/label correctness'}, indent=2))
    raise SystemExit(1 if errors else 0)
