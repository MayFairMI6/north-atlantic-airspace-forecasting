"""SUBSTANTIVE. Reconstruct point scores with a differential review-gain calculation."""
from itertools import combinations
from math import isclose
from statistics import fmean

import numpy as np
from pyproj import Geod

from .review_panels import OUT, read, digest, save

GEOD = Geod(ellps="WGS84")
ACTIONS = ("endpoint_spread","single","team")
TOLERANCE_METRES = 1e-7


def distance(a,b):
    return GEOD.inv(a[1],a[0],b[1],b[0])[2]


def audit():
    raw=read(OUT/"forecasts.json")["panels"]
    menus=read(OUT/"menus.json")["panels"]
    outcomes=read(OUT/"targets.json")["panels"]
    results=read(OUT/"results.json")
    decisions=read(OUT/"decision_seal.json")["decisions"]
    assigned=read(OUT/"assigned_log.json")["panels"]
    assert results["decision_sha256"]==digest(OUT/"decision_seal.json")
    assert results["target_sha256"]==digest(OUT/"targets.json")
    max_discrepancy=0.
    for row in results["detail"]:
        panel,method=row["panel"],row["method"]
        baseline=[]
        savings={}
        for case,predictions in sorted(raw[panel].items()):
            k=assigned[panel][case]
            p=outcomes[panel][case]
            if menus[panel]["domain"]=="storm":
                target=p[k]["target"]
            else:
                actual=p["branches"][k]
                target=[actual["lat_deg"],actual["lon_deg"]]
            endpoints=predictions["points"][method]
            initial=fmean(position[0] for position in endpoints.values()),fmean(position[1] for position in endpoints.values())
            base=distance(initial,target)
            baseline.append(base)
            savings[case]=base-distance(endpoints[k],target)
        mean=fmean(baseline)
        all_saved=[sum(savings[c] for c in pair) for pair in combinations(savings,2)]
        expected={"none":mean,"uniform":mean-fmean(all_saved)/len(savings),
                  "hindsight":mean-max(all_saved)/len(savings)}
        for arm in ACTIONS:
            picked=decisions[panel][arm]
            identifiers=picked if arm=="endpoint_spread" else picked["choices"]
            expected[arm]=mean-sum(savings[c] for c in identifiers)/len(savings)
        for arm,value in expected.items():
            diff=abs(row["scores"]["horizontal_m"][arm]-value)
            if diff>TOLERANCE_METRES:
                raise ValueError(f"Paired point loss differs for {panel}/{method}/{arm}")
            max_discrepancy=max(max_discrepancy,diff)
    for domain, summary in results["summary"].items():
        for method, method_result in summary.items():
            rows=[r for r in results["detail"] if r["domain"]==domain and r["method"]==method]
            for metric, policy in method_result["mean"].items():
                for k,value in policy.items():
                    assert isclose(value,np.mean([r["scores"][metric][k] for r in rows]),abs_tol=TOLERANCE_METRES)
    receipt=dict(correct=True,checked_horizontal_panel_comparisons=len(results["detail"])*6,
                 maximum_discrepancy_m=max_discrepancy,result_sha256=digest(OUT/"results.json"))
    save(OUT/"independent_point_audit.json",receipt)
    print(receipt)


if __name__=="__main__":
    audit()
