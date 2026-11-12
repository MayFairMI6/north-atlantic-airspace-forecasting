"""Frozen Qwen adapter: reads inference-only inputs, never QA answer references."""
import argparse
import json
import time
from pathlib import Path

from shared_visual_memory import digest, read_rows
from memory_readout_v2 import sources


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--inputs", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--prior-predictions", type=Path, help="Reuse answers for a citation-only diagnostic")
    args = p.parse_args()
    rows = read_rows(args.inputs)
    if not rows:
        raise ValueError("No approved QA inputs; complete review before inference")
    if args.out.exists() and any(args.out.iterdir()):
        raise ValueError("Use a new output directory")
    prior = None
    if args.prior_predictions is not None:
        metadata = json.loads(args.prior_predictions.with_name("run.json").read_text())
        if not metadata["completed"] or metadata["inputs_sha256"] != digest(args.inputs) or metadata["model"] != str(args.model):
            raise ValueError("Prior answers must come from a complete run on the same inputs and model")
        prior = {(row["case_id"], row["arm"]): row for row in read_rows(args.prior_predictions)}
        if len(prior) != len(rows):
            raise ValueError("Prior answer count differs from inputs")
    allowed = {"case_id", "arm", "budget", "question", "query_time", "frames", "dialogue"}
    for row in rows:
        if set(row) != allowed or row["dialogue"]:
            raise ValueError("Unexpected inference fields or hidden conversation history")
        if len(row["frames"]) != row["budget"] + 2:
            raise ValueError("Mismatched input image budget")
        for f in row["frames"]:
            if f["seconds"] > row["query_time"] or digest(args.root / f["file"]) != f["sha256"]:
                raise ValueError("Future or changed input image")
    # Heavy/model dependencies are intentionally loaded only after the review gate.
    import torch
    from PIL import Image
    from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
    torch.manual_seed(17)
    processor = AutoProcessor.from_pretrained(args.model, local_files_only=True, use_fast=False,
                                             min_pixels=56 * 56, max_pixels=448 * 448)
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        args.model, torch_dtype=torch.float16, attn_implementation="sdpa",
        local_files_only=True).to("cuda").eval()
    args.out.mkdir(parents=True, exist_ok=True)
    metadata = dict(completed=False, model=str(args.model), gpu=torch.cuda.get_device_name(),
                    inputs_sha256=digest(args.inputs), training=False, paid_calls=0,
                    image_resolution="56*56 minimum,448*448 maximum pixels; fixed across arms",
                    generation="greedy;128 answer tokens plus24 citation tokens; no persistent dialogue",
                    accuracy_status="Raw inference only; answer/support adjudication separate",
                    citation_prompt="neutral identifiers v2",
                    prior_predictions_sha256=digest(args.prior_predictions) if prior is not None else None)
    def generate(question, frames, limit):
        images = [Image.open(args.root / f["file"]).convert("RGB") for f in frames]
        content = []
        for i, (f, im) in enumerate(zip(frames, images), 1):
            content.extend([dict(type="text", text=f"S{i}: {f['role']} frame at {f['seconds']:.3f}s"),
                            dict(type="image", image=im)])
        content.append(dict(type="text", text=question))
        messages = [dict(role="system", content="Use only supplied images and timestamps. Do not infer clearances, intention or hidden events. Say unknown if the evidence is insufficient."),
                    dict(role="user", content=content)]
        text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        batch = processor(text=[text], images=images, padding=True, return_tensors="pt").to("cuda")
        start = time.time()
        with torch.inference_mode():
            out = model.generate(**batch, do_sample=False, max_new_tokens=limit)
        ids = out[0, batch.input_ids.shape[1]:]
        eos = model.generation_config.eos_token_id
        eos = [eos] if isinstance(eos, int) else eos
        return dict(text=processor.tokenizer.decode(ids, skip_special_tokens=True),
                    input_tokens=int(batch.input_ids.shape[1]), output_tokens=len(ids),
                    truncated=bool(len(ids) and int(ids[-1]) not in eos), elapsed_seconds=time.time() - start)
    for row in rows:
        menu = {i: f["frame_id"] for i, f in enumerate(row["frames"], 1)}
        if prior is None:
            answer = generate(row["question"] + "\nAnswer in at most25 words, or unknown. Do not include source IDs.", row["frames"], 128)
        else:
            cached = prior[(row["case_id"], row["arm"])]
            if cached["frame_ids"] != list(menu.values()) or cached["budget"] != row["budget"]:
                raise ValueError("Prior frame order or budget differs from inputs")
            answer = cached["answer"]
        abstained = answer["truncated"] or answer["text"].lower().strip(" .") == "unknown"
        if abstained:
            citation = dict(text="unknown", truncated=False, input_tokens=0, output_tokens=0,
                            elapsed_seconds=0.0, skipped=True)
        else:
            citation = generate(row["question"] + "\nProvisional answer: " + answer["text"] +
                                "\nChoose one or two displayed source identifiers whose frames support the answer at the requested time. Any displayed identifier is eligible. Return only the identifiers separated by commas, or unknown if the evidence is absent.", row["frames"], 24)
        ids, status = sources(citation["text"], menu) if not citation["truncated"] else ([], "truncated")
        if abstained:
            ids = []
            status = "abstained_or_truncated"
        result = dict(case_id=row["case_id"], arm=row["arm"], budget=row["budget"],
                      frame_ids=list(menu.values()), answer=answer, citation=citation,
                      evidence_frame_ids=ids, source_parse_status=status)
        with (args.out / "predictions.jsonl").open("a") as stream:
            stream.write(json.dumps(result) + "\n")
    metadata.update(completed=True, requests=len(rows))
    (args.out / "run.json").write_text(json.dumps(metadata, indent=2) + "\n")


if __name__ == "__main__":
    main()
