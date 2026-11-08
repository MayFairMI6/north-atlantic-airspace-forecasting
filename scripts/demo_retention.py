"""Local synthetic debugger fixture: no models, images, labels, or accuracy score.

The budget uses len(text): CHARACTERS, never Qwen tokens. Imaginary frame paths
are metadata only and are never opened. Run from any working directory.
"""
import argparse
import json

from answer_contract import answer_question
from fair_memory import FairMemory
from scene_memory import bind_caption
from validate_cabin_probes import causal_turn


def synthetic_inputs():
    questions = [
        'Call the first sampled chunk Alpha. What colored shape is visible?',
        'Call the second sampled chunk Beta. What colored shape is visible?',
        'Correction to our labels: rename Alpha to Cedar. What colored shape is visible? State the updated chunk name.',
        'Before the correction, what was Cedar called? Give one source-frame ID supporting the colored shape associated with that chunk.',
    ]
    turns = []
    for number, question in enumerate(questions, 1):
        frames = [dict(frame_id=f'synthetic_f{4*(number-1)+i:02}',
                       file=f'NOT_A_REAL_IMAGE_{number}_{i}.png', seconds=float(number*10+i))
                  for i in range(1, 5)]
        turns.append(dict(turn=number, chunk=number, frames=frames, question=question))
    return dict(system_instruction='Synthetic debugging fixture only.',
                memory_budget=dict(unit='characters', cap='command-line value'),
                episodes=[dict(episode_id='synthetic', turns=turns)])


def fixture_generate(system, prompt, images, limit):
    """Exercise the answer contract without pretending to make a prediction."""
    return dict(text='unknown', finish_reason='eos', fixture_only=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cap', type=int, default=1800,
                        help='CHARACTER cap for both serialized state and rendered memory')
    args = parser.parse_args()
    inputs = synthetic_inputs()
    states = {policy: FairMemory(policy) for policy in ('fifo', 'structured')}
    print('SYNTHETIC FIXTURE ONLY. Budget unit: CHARACTERS (len), not model tokens.')
    print('No real images, model calls, reference labels, or accuracy claims.')
    for number in range(1, 5):
        turn = causal_turn(inputs, 'synthetic', number)['turn']
        observations = [bind_caption('Imaginary blue square in a synthetic fixture.',
                                     frame, turn, 'eos') for frame in turn['frames']]
        matched_images = None
        for policy, memory in states.items():
            memory.bound(len, turn['question'], cap=args.cap)
            before = memory.state()  # Breakpoint: evidence available BEFORE answering.
            image_ids = [f['id'] for f in before['images']]+[f['frame_id'] for f in turn['frames']]
            if matched_images is None:
                matched_images = image_ids
            assert image_ids == matched_images
            answer = answer_question(memory, turn, observations, fixture_generate)
            memory.ingest(turn, observations, len, cap=args.cap)
            after = memory.state()  # Breakpoint: only this bounded state survives.
            assert len(memory.wire()) <= args.cap and len(memory.prompt()) <= args.cap
            assert len(after['images']) <= 4 and len(image_ids) <= 8
            print(json.dumps(dict(turn=number, policy=policy,
                                  retained=[dict(kind=r['kind'], turn=r['turn'],
                                                 frame=r.get('frame')) for r in after['records']],
                                  characters=dict(serialized=len(memory.wire()), rendered=len(memory.prompt())),
                                  image_ids=image_ids, fixture_answer=answer['fields'],
                                  source_status=answer['source_status'])))


if __name__ == '__main__':
    main()
