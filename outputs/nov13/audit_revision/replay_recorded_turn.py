"""Step one archived turn through the real memory and answer code, with no model or API call.

The real Qwen tokenizer counts the 512-token budget. The archived model outputs for that
turn are returned in order by a stand-in generate() function, so answer_question parses the
exact text that Qwen (job 581676) or Gemini (recovery run) produced. Nothing is written.

    .venv/bin/python outputs/nov13/audit_revision/replay_recorded_turn.py --run gemini \
        --episode zurich --policy structured --turn 4

Set breakpoints in scripts/fair_memory.py, scripts/scene_memory.py and
scripts/answer_contract.py; see VSCODE_WALKTHROUGH.md.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'scripts'))

from answer_contract import answer_question  # noqa: E402
from fair_memory import FairMemory  # noqa: E402
from validate_cabin_probes import causal_turn  # noqa: E402

RUNS = {'qwen': 'outputs/nov13/run_581676/results.json',
        'gemini': 'outputs/nov13/gemini_comparison/run_20261107_recovery/results.json'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', choices=RUNS, default='qwen')
    p.add_argument('--episode', choices=['zurich', 'schiphol'], default='zurich')
    p.add_argument('--policy', choices=['fifo', 'structured'], default='structured')
    p.add_argument('--turn', type=int, choices=range(1, 7), default=4)
    args = p.parse_args()
    read = lambda rel: json.loads((ROOT/rel).read_text())
    inputs = read('outputs/audit/cabin_probes_v1/inference_inputs.json')
    cache = read('outputs/nov13/observation_cache.json')
    archived = read(RUNS[args.run])
    eid = f'commons_{args.episode}_cabin_v1'
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(ROOT/'data/private/qwen_tokenizer/66285546d2b821cf421d4f5eb2576359d3770cd3/tokenizer.json'))
    count = lambda s: len(tok.encode(s, add_special_tokens=False).ids)

    memory = FairMemory(args.policy)               # reset at episode start
    for n in range(1, args.turn+1):
        turn = causal_turn(inputs, eid, n)['turn']  # current question + four frames only
        observations = cache['episodes'][eid][str(n)]
        memory.bound(count, turn['question'])
        before = memory.state()                     # what the answer may use
        row = next(r for r in archived['episodes'][eid][args.policy] if r['turn'] == n)
        assert before == row['before'], 'replayed state differs from archive'
        if n == args.turn:
            recorded = iter(row['answer']['generations'])

            def generate(system, prompt, images, limit):
                g = next(recorded)                  # archived model text, not a new prediction
                return dict(text=g['text'], finish_reason=g['finish_reason'])

            answer = answer_question(memory, turn, observations, generate)
            for key in ('fields', 'evidence_frame_ids', 'source_status'):
                assert answer[key] == row['answer'][key], key
            print(json.dumps(dict(run=args.run, episode=args.episode, policy=args.policy, turn=n,
                                  question=turn['question'],
                                  turns_in_memory=sorted({r['turn'] for r in before['records']}),
                                  retained_image_ids=[f['id'] for f in before['images']],
                                  eligible_sources=[(s['frame'], s['via']) for s in answer['eligible_sources']],
                                  fields=answer['fields'], evidence=answer['evidence_frame_ids'],
                                  status=answer['source_status'],
                                  tokens=dict(serialized=count(memory.wire()), rendered=count(memory.prompt()))),
                             indent=1, ensure_ascii=False))
            return
        memory.ingest(turn, observations, count)
        memory = FairMemory(args.policy, json.loads(memory.wire()))  # JSON save/reload


if __name__ == '__main__':
    main()
