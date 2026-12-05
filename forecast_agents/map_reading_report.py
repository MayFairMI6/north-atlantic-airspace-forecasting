"""PROCEDURAL. Report SDK visual accuracy, paired failure fields and metered cost."""
import json
from pathlib import Path
from .map_reading import CONDITIONS,FIELDS,MODELS,OUT,read,score

def render(path):
    rows=score(path); gate=read(path/"gate.json")
    lines=["# Reading changing North Atlantic forecast maps","",
           "Two OpenAI models interpreted the same twelve Bluebird cases. The image conditions use the same north-up projected map and issue frame. The ordered view adds the two earlier timestamped observations. Numerical input describes the corresponding visible map features. All rendered frames show observations available at their own clocks; the issue overlay is a forecast.",
           "", "| Model | Evidence | All fields correct | Aircraft and clock | Side | Motion | All three disks | All timestamps | Future observable claims | Estimated USD |",
           "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    total=0;count=0
    reviewed=read(path/"evidence_review.json")["unsupported_future_claims"]
    unknown_charges=0
    for m in MODELS:
        for condition in CONDITIONS:
            subset=[r for r in rows if r["model"]==m and r["condition"]==condition]
            costs=[read(path/"runs"/r["case_id"]/m/condition/"result.json")["estimated_cost_usd"] for r in subset]
            amount=sum(x for x in costs if x is not None);total+=amount
            unknown_charges+=sum(x is None for x in costs)
            leak_ids={f["case_id"] for f in reviewed[m] if f["condition"]==condition}
            leak_ids.update(r["case_id"] for r in subset if (r["output"] or {}).get("future_turn")=="identifiable")
            count+=sum(len(read(path/"runs"/r["case_id"]/m/condition/"result.json")["provider_calls"]) for r in subset)
            checks=[r["checks"] for r in subset]
            lines.append(f"| {m} | {condition} | {sum(r['correct'] for r in subset)}/12 | "+
                 " | ".join(str(x) for x in (sum(c["aircraft_id"] and c["issue_time_s"] for c in checks),
                 sum(c["boundary_side"] for c in checks),sum(c["motion"] for c in checks),
                 sum(c["forecast_intersections"] for c in checks),sum(c["supporting_timestamps_s"] for c in checks),
                 len(leak_ids)))+f" | ${amount:.6f} |")
    recovery_file=path/"interruption_recovery.json"
    recovery=read(recovery_file)["replacements"] if recovery_file.is_file() else {}
    if recovery:
        lines+=["",f"{len(recovery)} additional Astra dispatches were interrupted before a response ID or token usage was saved. Their charges are unknown. The owner authorized exactly one replacement per interrupted cell; the replacements are included in the table. [Recovery authorization and original receipt hashes](interruption_recovery.json)."]
    lines+=["",f"Scored provider responses: {count}; total dispatch records including interruptions: {count+len(recovery)}. Estimated known usage: ${total:.6f}. Unpriced cells: {unknown_charges}. Incomplete cells: {sum(r['status']!='completed' for r in rows)}.",
            f"Decision: {gate['selected_model'] or 'Neither model qualified'}. The pilot requires at least ten sequence cases with every scored field correct and no claim of access to an actual future across the three modes. The two models also use different reasoning efforts, so the comparison describes these configurations. The numerical condition has access to coordinates without pixel-reading error.",
            "", "## Temporal evidence",""]
    for m in MODELS:
        comparisons=[]
        for case in sorted({r["case_id"] for r in rows}):
            single=next(r for r in rows if r["case_id"]==case and r["model"]==m and r["condition"]=="single_frame")
            seq=next(r for r in rows if r["case_id"]==case and r["model"]==m and r["condition"]=="ordered_frames")
            if not single["output"] or not seq["output"]:continue
            if single["checks"]["motion"] and seq["checks"]["motion"] and single["output"]["motion"]!=seq["output"]["motion"]:
                comparisons.append((seq["correct"] and single["correct"],case,single,seq))
        if comparisons:
            _,case,ss,sq=sorted(comparisons,key=lambda v:(not v[0],v[1]))[0]
            lines.extend([f"**{m}, {case}**. One frame: {ss['output']['motion']}. Ordered frames: {sq['output']['motion']}.",
                          "",sq["output"]["evidence"],"",f"[Single-frame receipt](runs/{case}/{m}/single_frame/result.json) · [Sequence receipt](runs/{case}/{m}/ordered_frames/result.json)",""])
    lines += ["## Errors by case","","Each field below differed from its geometry-derived key.","",
              "| Case | Model | Condition | Fields missed |","|---|---|---|---|"]
    for r in rows:
        if not r["correct"]:
            misses=", ".join(k for k in FIELDS if not r["checks"][k])
            lines.append(f"| {r['case_id']} | {r['model']} | {r['condition']} | {misses} |")
    (path/"REPORT.md").write_text("\n".join(lines)+"\n")

if __name__=="__main__":
    import sys
    render(Path(sys.argv[1]) if len(sys.argv)>1 else OUT)
