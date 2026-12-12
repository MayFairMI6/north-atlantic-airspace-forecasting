"""SUBSTANTIVE. Independently check direction weights and the published fresh selection table."""
from collections import Counter, defaultdict
from itertools import combinations
from math import isclose
from statistics import fmean
import json

from .budget_receipts import OUT, audit, digest, read, require


def subset_errors(selected, direction, effect):
    """Compute the direction estimate as a mean of group means, without the weight solver."""
    overall = fmean(effect.values())
    plain = fmean(effect[i] for i in selected)
    counts = Counter(direction.values())
    groups = defaultdict(list)
    for i in selected:
        groups[direction[i]].append(effect[i])
    if counts.keys() == groups.keys():
        estimate = sum(n * fmean(groups[key]) for key,n in counts.items()) / len(effect)
    else:
        estimate = plain
    return abs(plain-overall), abs(estimate-overall)


def verify():
    proof = read(OUT/'decision_audit.json')
    require(audit()==proof['audit'], 'Decision audit changed')
    require(proof['verified_utc']>=proof['audit']['last_api_completion'], 'Outstanding requests at sealing')
    released = read(OUT/'outcome_manifest.json')
    require(released['choice_freeze_sha256']==proof['audit']['seal_sha256'], 'Unmatched choices')
    result = read(OUT/'results.json')
    require(result['outcome_manifest_sha256']==digest(OUT/'outcome_manifest.json'), 'Outcomes changed')
    development = read(OUT/'estimator_protocol.json')
    require(digest(OUT/'development_results.json')==development['development_results_sha256'], 'Development evidence mismatch')
    for name,h in development['development_artifact_sha256'].items():
        require(digest(OUT.parent/name)==h, name)
    rows = {r['case_id']:r for r in result['profiles']}
    choices = read(OUT/'frozen_choices.json')
    require(set(rows)==set(choices['profile_order']), 'Cohort mismatch')
    table = {k:defaultdict(list) for k in (2,3,4)}
    for cid, row in rows.items():
        name = f'unblinded_panels/{cid}.json'
        require(digest(OUT/name)==released['panel_sha256'][name], name)
        menu = read(OUT/'inputs'/cid/'menu.json')['candidates']
        direction = {c['candidate_id']:c['initial_bearing_deg'] for c in menu}
        effect = {}
        for candidate in read(OUT/name)['candidates']:
            c = candidate['candidate_id']
            cell = candidate['flow_cell_horizontal_error_km']
            effect[c] = 1000*((cell['turn_long'] - cell['straight_long']) -
                              (cell['turn_short'] - cell['straight_short']))
            require(isclose(effect[c], row['candidate_outcomes_m'][c], abs_tol=1e-7), c)
        for k in range(2,7):
            # The development stage chose a direction-balanced subset at every k.
            # For a two-level direction variable only the count of eastbound cases is needed.
            reference = development['comparators'][str(k)]
            require(reference['selector']=='direction_balanced', 'Unexpected development rule')
            groups = list(combinations(effect,k))
            east = sum(v==90 for v in direction.values())
            imbalance = [abs(8*sum(direction[i]==90 for i in ids)-k*east) for ids in groups]
            scores = [subset_errors(ids,direction,effect) for ids in groups]
            baseline = fmean(s[reference['weight']=='direction'] for s,d in zip(scores,imbalance) if d==min(imbalance))
            uniform = fmean(s[0] for s in scores)
            controls = row['budgets'][str(k)]['controls']
            for a,b in [(baseline, controls['direction_balanced'][reference['weight']]),
                        (uniform, controls['uniform']['equal'])]:
                require(isclose(a,b['mean_loss_km']*1000,abs_tol=1e-7), 'Subset loss mismatch')
            if k in table:
                table[k]['uniform'].append(uniform)
                table[k]['frozen_rule'].append(baseline)
                # Post hoc: enumerate uniformly over sets covering both directions.
                # Each set is post-stratified to this panel's own direction shares.
                covered = [weighted for ids, (_, weighted) in zip(groups, scores, strict=True)
                           if len({direction[i] for i in ids}) == 2]
                require(covered, 'No two-direction subsets for this profile')
                table[k]['post_hoc_both_directions'].append(fmean(covered))
        for choice in choices['decisions']:
            if choice['case_id']!=cid:
                continue
            k,arm,rnd = choice['budget'],choice['arm'],choice['round']
            expected = row['budgets'][str(k)]['decisions'][str(rnd)][arm]
            require(set(expected['selection'])==set(choice['selection']), 'Selection changed')
            errors = subset_errors(choice['selection'],direction,effect)
            for weighting,error in zip(('equal','direction'),errors):
                require(isclose(error,expected['weights'][weighting]['loss_m'],abs_tol=1e-7), 'Estimate changed')
                if rnd==1:
                    table[k][arm+'_'+weighting].append(error)
    for columns in table.values():
        require(all(len(values)==24 for values in columns.values()), 'Incomplete profile means')
    return {str(k):{name:fmean(values) for name,values in data.items()} for k,data in table.items()}


if __name__=='__main__':
    print(json.dumps(verify(),indent=2))
