"""PROCEDURAL. Render the measured decisions, citations and paired comparisons offline."""
import json
from pathlib import Path

def read(path):
    return json.loads(path.read_text())

def render(root):
    root=Path(root)
    completion=read(root/"completion.json")
    lines=["# North Atlantic specialist decisions", "",
           "The research question asks how longer gaps between aircraft reports change ten-minute forecast errors on matched straight and turning Bluebird profiles. All flight outcomes are simulated. Whole observation schedules are drawn from recorded Gander–Shanwick development windows.",
           "", "The experiment agent owns the aircraft, eligible boundary and wind. The surveillance agent owns the long-gap definition. The analyst owns the primary metric, may request one revision from a proposal owner, and may precommit one independent schedule-seed replication. Only the simulation and numerical forecasting code calculate positions, forecast distributions or scores. A staged evidence check prevents outcome access before commitment.",
           "", "The team drafted its first two proposals independently and exchanged them before the analyst froze each design. The single OpenAI agent shared its earlier proposals and sources across roles. The fixed workflow used deterministic decisions. All three saw the same eligible catalog and development memory within a stage. Two selected designs can differ in metric or weather, so the interaction estimates across architectures do not themselves rank the architectures.",
           "", "| Stage | Workflow | Boundary / aircraft / wind | Long-gap group | Primary metric | Flow interaction (km) | Protocol / process / reading checks | API calls / estimated USD |",
           "|---|---|---|---|---|---:|---|---|"]
    sections=[]
    for stage in ("development","transfer"):
        for arm in ("fixed","single","team"):
            folder=root/stage/arm
            result=read(folder/"result.json"); study=read(folder/"study.json"); events=read(folder/"exchange.json")
            d=study["design"]; fx=study["paired_gap_penalty"]["source_heading_aligned_flow"][d["primary_metric"]]
            use=read(folder/"usage.json") if (folder/"usage.json").exists() else {"calls":0,"estimated_cost_usd":0}
            grades=[result["design_grade"]["substantive"],result["design_grade"]["process"],result["reading_grade"]]
            grades_text=" / ".join(f"{g['passed_checks']}/{g['total_checks']}" for g in grades)
            lines.append(f"| {stage} | [{arm}]({stage}/{arm}/exchange.json) | {d['boundary']} / {d['aircraft']} / {d['weather']} | {d['tail_definition']} | {d['primary_metric']} | {fx['turn_minus_straight']:+.3f} | {grades_text} | {use['calls']} / ${use['estimated_cost_usd']:.6f} |")
            secs=[f"### {stage.title()} · {arm}", ""]
            for event in events:
                if event["kind"]=="retrieval":
                    citations=", ".join(c["id"] for c in event["cards"])
                    secs.append(f"- {event['role'].title()} retrieved {citations}.")
                if event["kind"] in ("proposal","revision"):
                    p=event["decision"];secs.append(f"- {event['role'].title()} ({event['kind']}): {p['rationale']} Sources: {', '.join(p['citations'])}.")
                if event["kind"]=="revision_request":
                    secs.append(f"- Analyst asked {event['target']}: {event['question']}")
                if event["kind"]=="experience_decision":
                    secs.append(f"- Memory decision: **{event['use']}** ({event['memory_id']}). {event['reason']}")
                if event["kind"]=="freeze":
                    secs.append(f"- Analyst locked the protocol: {event['rationale']} Sensitivity check: {event['challenge']}.")
            secs.extend(["",f"Flow's signed long-minus-short change was {fx['straight_long_minus_short']:+.3f} km on the straight profile and {fx['turn_long_minus_short']:+.3f} km on the turning profile. Their difference was {fx['turn_minus_straight']:+.3f} km. A positive interaction means the change was larger on the turning profile. The signed changes establish whether error increased in each individual profile.",
            "",f"Returned interpretation: {result['reading']['interpretation']}",
            "",f"[Flight and schedule receipts]({stage}/{arm}/study.json) · [Grades]({stage}/{arm}/result.json) · [Independent numerical replay]({stage}/{arm}/reproduced.json)"])
            if result["has_replicate"]:
                rep=read(folder/"replicate.json")
                ri=rep["paired_gap_penalty"]["source_heading_aligned_flow"][d["primary_metric"]]["turn_minus_straight"]
                secs.extend(["",f"With the precommitted alternative schedule seed, the interaction was {ri:+.3f} km. [Sensitivity receipt]({stage}/{arm}/replicate.json)"])
            for g in grades:
                failed=[k for k,x in g["checks"].items() if isinstance(x,dict) and x.get("passed") is False]
                if failed:secs.append("Checks requiring attention: "+", ".join(failed)+".")
            sections.extend(secs+[""])
    lines.extend(["",f"Total new API usage was estimated at ${completion['new_estimated_usd']:.8f}. [Protocol and seeds](protocol.json) · [Completion and memory hash](completion.json)",
        "", "## What was learned", "",
        "After the development stage, each distinct design and numerical result was independently reproduced in a fresh process. Verified development entries were admitted to a common immutable snapshot for the transfer stage. Overlapping designs may produce a single entry. The held-out scores cannot update that memory. No model weights were changed. Retrieval and tested experience do not establish that the settings are optimal, representative of all Atlantic flights or attributable to a datalink fault.",
        "", "## Decisions and outcomes",""]+sections)
    (root/"REPORT.md").write_text("\n".join(lines)+"\n")

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    render(p.parse_args().directory)
