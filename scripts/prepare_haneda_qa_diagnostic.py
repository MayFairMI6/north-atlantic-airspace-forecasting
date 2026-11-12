"""Build an exploratory single-clip QA diagnostic using the shared selector."""
import argparse
import json
from pathlib import Path

import numpy as np

from shared_visual_memory import conditions, digest, select_history, write_rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source = args.root / "outputs/shared_memory_budget"
    protocol = json.loads((source / "haneda_qa_protocol.json").read_text())
    metadata = json.loads((source / "haneda_frames.json").read_text())
    questions = json.loads((source / "haneda_qa_references.json").read_text())
    cutoff = protocol["query_time"]
    frames = []
    for frame in metadata["frames"]:
        if not 1 <= frame["seconds"] <= cutoff:
            continue
        if digest(args.root / frame["file"]) != frame["sha256"]:
            raise ValueError("Changed source frame")
        frames.append(dict(frame_id=f"HND:{int(frame['seconds'])}", seconds=frame["seconds"],
                           file=frame["file"], sha256=frame["sha256"]))
    if len(frames) != 32 or frames[-1]["seconds"] != cutoff:
        raise ValueError("Unexpected observed prefix")
    import torch
    from PIL import Image
    from torchvision.models import resnet18, ResNet18_Weights
    from torchvision.transforms import Compose, Normalize, Resize, ToTensor
    encoder = resnet18(weights=ResNet18_Weights.IMAGENET1K_V1)
    encoder.fc = torch.nn.Identity()
    encoder = encoder.cuda().eval()
    transform = Compose([Resize((224, 224)), ToTensor(),
                         Normalize([.485, .456, .406], [.229, .224, .225])])
    with torch.inference_mode():
        batch = torch.stack([transform(Image.open(args.root / f["file"]).convert("RGB")) for f in frames]).cuda()
        features = torch.nn.functional.normalize(encoder(batch), dim=1).cpu().numpy()
    current = [dict(f, role="current") for f in frames[-2:]]
    historical = [dict(f, role="historical") for f in frames[:-2]]
    by_id = {f["frame_id"]: f for f in historical}
    selected = {arm: [historical[i] for i in select_history(features, budget, policy)]
                for arm, budget, policy in conditions()}
    inputs, coverage = [], []
    for ref in questions:
        # Oracle is a perception control. Its reference-informed frames are kept
        # separate from the seven causal, question-independent policies.
        oracle = [by_id[group[0]] for group in ref["evidence_groups"]]
        arms = dict(selected, oracle_evidence=oracle)
        for arm, history in arms.items():
            provided = history + current
            ids = {f["frame_id"] for f in provided}
            inputs.append(dict(case_id=ref["case_id"], arm=arm, budget=len(history),
                               question=ref["question"], query_time=cutoff, frames=provided, dialogue=[]))
            coverage.append(dict(case_id=ref["case_id"], arm=arm,
                                 all_support_present=all(ids.intersection(group) for group in ref["evidence_groups"]),
                                 answerable=ref["answerable"], frame_ids=sorted(ids)))
    args.out.mkdir(parents=True, exist_ok=True)
    write_rows(args.out / "qa_inputs.jsonl", inputs)
    write_rows(args.out / "evidence_coverage.jsonl", coverage)
    np.save(args.out / "features.npy", features)
    print(json.dumps(dict(requests=len(inputs), questions=len(questions), encoded_frames=len(frames),
                          protocol_sha256=digest(source / "haneda_qa_protocol.json"),
                          independent_human_review=False, paid_calls=0)))


if __name__ == "__main__":
    main()
