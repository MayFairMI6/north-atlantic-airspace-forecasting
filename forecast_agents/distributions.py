"""SUBSTANTIVE. Recover simulated endpoint draws and verify the archived forecast centers.

The inputs to local_predictions are only three observed positions and the target
clock. The realized target enters solely in the subsequent energy-score calculation.
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT/"outputs/forecast_pilot/boundary_age_v1"
DEST = ROOT/"outputs/forecast_pilot/atlantic_agent_comparison_v1/distributions"

def main():
    sys.path.insert(0,str(ROOT/"scripts"))
    import torch
    import pilot_openai_report_age as pilot
    from boundary_age_geometry import ARC_KM_PER_DEGREE, heading_to_east_north
    from score_oceanic_twin_cadence import freeze_model,load_protocol,east_north
    from run_oceanic_report_forecasts import errors
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    fitted, _, _, _ = freeze_model(load_protocol())
    cases=json.loads((ARCHIVE/"cases.json").read_text())["cases"]
    DEST.mkdir(parents=True,exist_ok=True)
    features=[]
    for c in cases:
        if c["weather"]!="steady" or c["aircraft"]!="E1" or c["age_min"] not in (0,10):
            continue
        reports=np.asarray(c["report_lat_lon"])
        xy=east_north(reports,reports[-1])/1000
        local=pilot.local_predictions(np.asarray(c["report_minutes"]),xy,c["target_min"],fitted)
        truth=np.asarray(c["truth_east_north_km"])
        meta={"case_id":c["case_id"],"energy_score_km":{}, "ensembles":{}}
        lat,lon=c["origin_lat_lon"]
        def coords(points):
            return np.column_stack((lon+points[:,0]/(ARC_KM_PER_DEGREE*np.cos(np.deg2rad(lat))),
                                    lat+points[:,1]/ARC_KM_PER_DEGREE))
        for name,stacks in local.items():
            energies=[]
            for raw,ref in zip(stacks,c["baselines"][name],strict=True):
                en=np.asarray([heading_to_east_north(c,row/1000) for row in raw[0]])
                np.testing.assert_allclose(en.mean(axis=0),ref["center_east_north_km"],atol=.00001,rtol=0)
                energy=errors(en[None,:,:],truth[None,:])[1].item()
                energies.append(energy)
                props={"source":"Bluebird simulation","case_id":c["case_id"],"age_min":c["age_min"],
                       "method":name,"seed":ref["seed"],"draw_count":len(en)}
                for idx,point in enumerate(coords(en)):
                    features.append({"type":"Feature","properties":{**props,"layer":"endpoint","draw":idx,
                                    "weight_within_seed":1/len(en)},"geometry":{"type":"Point","coordinates":point.tolist()}})
                theta=np.linspace(0,2*np.pi,129)
                disk=en.mean(axis=0)+ref["radius80_km"]*np.column_stack((np.cos(theta),np.sin(theta)))
                ring=coords(disk).tolist()
                ring[-1]=ring[0]
                features.append({"type":"Feature","properties":{**props,"layer":"source-calibrated disk",
                    "nominal_coverage":0.8,"radius_km":ref["radius80_km"]},
                    "geometry":{"type":"Polygon","coordinates":[ring]}})
            meta["energy_score_km"][name]=float(np.mean(energies))
            meta["ensembles"][name]={"seeds":[r["seed"] for r in c["baselines"][name]],
                                      "draws_per_seed":int(stacks.shape[2])}
        (DEST/(c["case_id"]+".json")).write_text(json.dumps(meta,indent=2)+"\n")
    (DEST/"atlantic_forecasts.geojson").write_text(json.dumps({"type":"FeatureCollection","features":features})+"\n")
    print("Verified endpoints and disks:", len(features), "features")

if __name__=="__main__":
    main()
