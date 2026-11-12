"""Read-only audit checks for the November 13 evidence (no model/API calls, no writes to archives).

Run from the project root with the project virtualenv (needs `tokenizers`):

    .venv/bin/python outputs/nov13/audit_revision/audit_checks.py

It prints a summary and writes outputs/nov13/audit_revision/audit_checks_output.json.
Every check reads frozen inputs, archived raw results and offline labels; nothing archived
is modified. Offline labels are opened only here, after inference, for scoring checks.
"""
import copy
import hashlib
import itertools
import json
import re
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'scripts'))

from answer_contract import answer_question, evidence_menu, question_fields, parse_choices  # noqa: E402
from fair_memory import FairMemory  # noqa: E402
from scene_memory import compact, render_records  # noqa: E402
from validate_cabin_probes import causal_turn  # noqa: E402
from review_fair_comparison import reference_match  # noqa: E402

N13 = ROOT/'outputs/nov13'
PROBES = ROOT/'outputs/audit/cabin_probes_v1'
read = lambda p: json.loads(Path(p).read_text())
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()

inputs = read(PROBES/'inference_inputs.json')
labels = read(PROBES/'reference_labels_offline.json')
manifest = read(PROBES/'frame_manifest.json')
cache = read(N13/'observation_cache.json')
frozen = read(N13/'frozen_settings.json')
qwen = read(N13/'run_581676/results.json')
gemini = read(N13/'gemini_comparison/run_20261107_recovery/results.json')
oracle = read(N13/'oracle_diagnostic/run_581869/results.json')
REF = {e['episode_id']: {t['turn']: t for t in e['turns']} for e in labels['episodes']}
TOK = ROOT/'data/private/qwen_tokenizer'/frozen['model_revision']/'tokenizer.json'
from tokenizers import Tokenizer  # noqa: E402
_tok = Tokenizer.from_file(str(TOK))
count = lambda s: len(_tok.encode(s, add_special_tokens=False).ids)
out = {}

# A. Frozen identities ------------------------------------------------------
a = {}
for name, expected in frozen['script_sha256'].items():
    a['current scripts/'+name] = sha(ROOT/'scripts'/name) == expected
    a['executed run_581676/'+name] = sha(N13/'run_581676/executed_scripts'/name) == expected
a['inference_inputs'] = sha(PROBES/'inference_inputs.json') == frozen['input_sha256']
a['frame_manifest'] = sha(PROBES/'frame_manifest.json') == frozen['frames_sha256']
a['observation_cache'] = sha(N13/'observation_cache.json') == frozen['cache_sha256']
a['tokenizer'] = sha(TOK) == frozen['tokenizer_sha256']
freeze = read(PROBES/'annotation_freeze.json')['sha256']
a['labels_frozen_2026-10-16'] = sha(PROBES/'reference_labels_offline.json') == freeze['reference_labels_offline.json']
img_ok = all(sha(ROOT/'data/private/cabin_probes_v1'/f['model_image']) == f['sha256']
             for s in manifest for f in s['frames'])
a['all_48_model_images'] = img_ok
gem_exec = N13/'gemini_comparison/run_20261107_recovery'
gem_hash = read(gem_exec/'code_sha256.json')
for name, expected in gem_hash.items():
    a['gemini executed '+name] = sha(gem_exec/'executed_scripts'/name) == expected == sha(ROOT/'scripts'/name)
out['A_identity_checks'] = a

# B. CPU replay of bounded states (real tokenizer) vs archived Qwen and Gemini --------
b = dict(rows=0, qwen_state_mismatches=[], gemini_state_mismatches=[], token_mismatches=[])
replayed = {}
for ep in inputs['episodes']:
    eid = ep['episode_id']
    states = {p: FairMemory(p) for p in ('fifo', 'structured')}
    for n in range(1, 7):
        turn = causal_turn(inputs, eid, n)['turn']
        obs = cache['episodes'][eid][str(n)]
        for p, m in states.items():
            m.bound(count, turn['question'])
            before = m.state()
            m.ingest(turn, obs, count)
            after = m.state()
            replayed[(eid, p, n)] = (before, after)
            for run, bucket in ((qwen, 'qwen_state_mismatches'), (gemini, 'gemini_state_mismatches')):
                row = next(r for r in run['episodes'][eid][p] if r['turn'] == n)
                if row['before'] != before or row['after'] != after:
                    b[bucket].append((eid, p, n))
            row = next(r for r in qwen['episodes'][eid][p] if r['turn'] == n)
            if row['after_tokens'] != dict(serialized=count(m.wire()), rendered=count(m.prompt())):
                b['token_mismatches'].append((eid, p, n))
            states[p] = FairMemory(p, json.loads(m.wire()))
            b['rows'] += 1
out['B_state_replay'] = b

# C. Replay recorded generations through the unchanged answer contract ----------------
c = dict(rows=0, mismatches=[], menu_numbering_errors=[], image_list_errors=[])
for run_name, run in (('qwen', qwen), ('gemini', gemini)):
    for eid, pols in run['episodes'].items():
        for p, rows in pols.items():
            for row in rows:
                n = row['turn']
                turn = causal_turn(inputs, eid, n)['turn']
                obs = cache['episodes'][eid][str(n)]
                mem = FairMemory(p, row['before'])
                recorded = iter(row['answer']['generations'])
                menu, _ = evidence_menu(mem, turn, obs)

                def gen(system, prompt, images, limit, recorded=recorded, menu=menu, row=row):
                    g = next(recorded)
                    ids = [f.get('frame_id', f.get('id')) for f in images]
                    if ids != row['matched_image_ids']:
                        c['image_list_errors'].append((run_name, eid, p, n))
                    if g['field'] == 'source_choices':
                        for k, r in menu.items():
                            if f"S{k}: {r['frame']}" not in prompt:
                                c['menu_numbering_errors'].append((run_name, eid, p, n, k))
                    return dict(text=g['text'], finish_reason=g['finish_reason'])
                ans = answer_question(mem, turn, obs, gen)
                keep = ('fields', 'evidence_frame_ids', 'source_status', 'structurally_complete')
                if any(ans[k] != row['answer'][k] for k in keep):
                    c['mismatches'].append((run_name, eid, p, n))
                c['rows'] += 1
out['C_answer_contract_replay'] = c

# D. Recompute citation-valid and fully-supported counts ------------------------------
# Content judgments: the archived reviews (Qwen offline_review notes; Gemini semantic_review)
# agree with this audit's own read of the frames for every citation-valid row.
def tally(run):
    t = {}
    for eid, pols in run['episodes'].items():
        for p, rows in pols.items():
            for row in rows:
                ref = REF[eid][row['turn']]
                ok = reference_match(row['answer']['evidence_frame_ids'], ref)
                d = t.setdefault(p, dict(all=0, delayed=0, statuses={}))
                d['all'] += ok
                d['delayed'] += ok and ref['delayed_visual_probe']
                s = row['answer']['source_status']
                d['statuses'][s] = d['statuses'].get(s, 0)+1
    return t
out['D_citation_valid_counts'] = dict(qwen=tally(qwen), gemini=tally(gemini))

# E. Delayed-evidence availability, FIFO occupancy and retained-image age --------------
e = dict(fifo_delayed_menus=[], structured_delayed_menus=[], turns_present_before=[],
         retained_image_chunks_vs_turn=[], one_turn_candidate_tokens=[])
for (eid, p, n), (before, after) in sorted(replayed.items()):
    e['turns_present_before'].append((eid[8:14], p, n, sorted({r['turn'] for r in before['records']})))
    e['retained_image_chunks_vs_turn'].append((eid[8:14], p, n, sorted({f['chunk'] for f in before['images']})))
    if n >= 4:
        turn = causal_turn(inputs, eid, n)['turn']
        menu, _ = evidence_menu(FairMemory(p, before), turn, cache['episodes'][eid][str(n)])
        bucket = 'fifo_delayed_menus' if p == 'fifo' else 'structured_delayed_menus'
        e[bucket].append((eid[8:14], n, [(r['frame'], r['via']) for r in menu.values()]))
for ep in inputs['episodes']:
    eid = ep['episode_id']
    for n in range(1, 7):
        turn = causal_turn(inputs, eid, n)['turn']
        m = FairMemory('fifo')
        m.ingest(turn, cache['episodes'][eid][str(n)], lambda s: 0)  # unbounded single turn
        e['one_turn_candidate_tokens'].append((eid[8:14], n, count(m.wire()), count(m.prompt())))
out['E_availability_structure'] = e

# F. Answer-position bias in forced-choice probes --------------------------------------
# (options exactly as written, in the order the question lists them; phrase that the frozen
#  reference answer uses for the FIRST listed option)
OPTIONS = [
    ('zurich', 2, ['patchwork fields and settlements', 'only close airfield pavement'], 'patchwork fields'),
    ('zurich', 3, ['warmly lit while the lower portion is shadowed', 'uniformly dark'], 'warmly lit'),
    ('zurich', 4, ['broken white clouds visible', 'only unobstructed terrain'], 'broken white clouds were visible'),
    ('zurich', 5, ['broken white clouds beyond the engine', 'the warm-lit top of the engine casing'], 'broken-cloud view came earlier'),
    ('schiphol', 1, ['a broad straight water channel beside industrial basins', 'dense forest', 'close airfield pavement'], 'water channel'),
    ('schiphol', 2, ['storage tanks', 'aircraft', 'houses'], 'storage tanks'),
    ('schiphol', 3, ['green fields', 'a broad industrial water channel'], 'green fields'),
    ('schiphol', 4, ['a broad straight water channel beside industrial basins', 'dense forest', 'close airfield pavement'], 'water channel'),
    ('schiphol', 5, ['the industrial water-channel view', 'the field-dominated view'], 'water-channel view came earlier'),
]
f_rows = []
for src, n, opts, first_phrase in OPTIONS:
    eid = f'commons_{src}_cabin_v1'
    q = next(t for e_ in inputs['episodes'] if e_['episode_id'] == eid for t in e_['turns'] if t['turn'] == n)['question']
    assert all(o in q for o in opts), (src, n)
    assert [q.index(o) for o in opts] == sorted(q.index(o) for o in opts), (src, n)
    ref = REF[eid][n]['reference_answer'].lower()
    f_rows.append(dict(source=src, turn=n, options=len(opts), correct_option_listed_first=first_phrase in ref))
out['F_first_option_bias'] = dict(rows=f_rows, first_correct=sum(r['correct_option_listed_first'] for r in f_rows),
                                  forced_choice_items=len(f_rows),
                                  note='Zurich turn 1 also asks a yes/no clause whose reference answer is yes.')

# G. Trivial baseline: first-listed option + uniformly random eligible citation ----------
def chance(run, policy, named_frame_for_immediate):
    total = Fraction(0)
    delayed = Fraction(0)
    for eid, pols in run['episodes'].items():
        for row in pols[policy]:
            n, ref = row['turn'], REF[eid][row['turn']]
            if eid.startswith('commons_zurich') and n == 1:
                continue  # open-ended component question: no position heuristic, count as 0
            spec = question_fields(row['question'])
            menu = [s['frame'] for s in row['answer']['eligible_sources']]
            if n == 6:
                fields = row['answer']['fields']  # names are deterministic parser outputs
                if fields.get('old_name') != ref['answer_components']['old_alias']:
                    continue
            if not ref['delayed_visual_probe'] and named_frame_for_immediate:
                named = re.findall(r'\b[a-z]+_f\d{2}\b', row['question'])
                p = Fraction(int(bool(named) and named[0] in ref['required_evidence_any_of']))
            else:
                k = spec['sources']
                perms = list(itertools.permutations(menu, k)) if len(menu) >= k else []
                p = Fraction(sum(reference_match(list(x), ref) for x in perms), len(perms)) if perms else Fraction(0)
            total += p
            delayed += p if ref['delayed_visual_probe'] else 0
    return dict(expected_supported_all=float(total), expected_supported_delayed=float(delayed))
out['G_trivial_baseline_using_archived_menus'] = {
    p: dict(random_citation=chance(qwen, p, False), named_frame_for_immediate=chance(qwen, p, True))
    for p in ('fifo', 'structured')}

# H. Selector behaviour and decoding facts ---------------------------------------------
def selector(run):
    outs = [g['text'].strip() for pols in run['episodes'].values() for rows in pols.values()
            for r in rows for g in r['answer']['generations'] if g['field'] == 'source_choices']
    return dict(calls=len(outs), unknown=sum(o.lower() == 'unknown' for o in outs))
oracle_single = [(c_['episode_id'][8:14], c_['turn'], [s['frame'] for s in c_['answer']['eligible_sources']],
                  [g['text'] for g in c_['answer']['generations'] if g['field'] == 'source_choices'])
                 for c_ in oracle['cases'] if len(c_['answer']['eligible_sources']) == 1]
gem_gens = [g for pols in gemini['episodes'].values() for rows in pols.values() for r in rows
            for g in r['answer']['generations']]
out['H_selector_and_decoding'] = dict(
    qwen_main=selector(qwen), gemini_main=selector(gemini),
    oracle=dict(calls=len(oracle['cases']), unknown=sum(
        g['text'].strip().lower() == 'unknown' for c_ in oracle['cases'] for g in c_['answer']['generations']
        if g['field'] == 'source_choices'), single_eligible_source_cases=oracle_single),
    qwen_limits=dict(do_sample=frozen['do_sample'], field=frozen['answer_field_max_tokens'],
                     source=frozen['source_choice_max_tokens']),
    gemini=dict(generations=len(gem_gens), thoughts_counter_absent=sum(
        'thoughtsTokenCount' not in (g.get('gemini_usage') or {}) for g in gem_gens),
        finish=sorted({g['finish_reason'] for g in gem_gens}),
        max_output_tokens=read(N13/'gemini_comparison/config.json')['max_output_tokens'],
        sampling='provider default (no temperature/topP/seed in payload)'))

# I. Specific cases ----------------------------------------------------------------------
zr = next(r for r in gemini['episodes']['commons_zurich_cabin_v1']['structured'] if r['turn'] == 4)
sc6 = next(r for r in gemini['episodes']['commons_schiphol_cabin_v1']['structured'] if r['turn'] == 6)
fifo_z4 = next(r for r in qwen['episodes']['commons_zurich_cabin_v1']['fifo'] if r['turn'] == 4)
fifo_s4 = next(r for r in qwen['episodes']['commons_schiphol_cabin_v1']['fifo'] if r['turn'] == 4)
menu6 = {i: s for i, s in enumerate(sc6['answer']['eligible_sources'], 1)}
out['I_cases'] = dict(
    gemini_zurich_t4=dict(images_in_prompt=zr['matched_image_ids'], cited=zr['answer']['evidence_frame_ids'],
                          cited_frame_image_in_prompt=any(i in zr['matched_image_ids'] for i in zr['answer']['evidence_frame_ids']),
                          retained_caption=[r['text'] for r in zr['before']['records'] if r.get('frame') == 'zurich_f01']),
    gemini_schiphol_t6_selector_text=[g['text'] for g in sc6['answer']['generations'] if g['field'] == 'source_choices'],
    gemini_schiphol_t6_status=sc6['answer']['source_status'],
    qwen_fifo_delayed_content=[dict(turn=r['turn'], src=s, turns_in_memory=sorted({x['turn'] for x in r['before']['records']}),
                                    answer=r['answer']['fields']) for s, r in (('zurich', fifo_z4), ('schiphol', fifo_s4))])

# J. Label isolation in inference code -------------------------------------------------
j = {}
for name in ('fair_comparison.py', 'answer_contract.py', 'fair_memory.py', 'scene_memory.py', 'gemini_comparison.py'):
    text = (ROOT/'scripts'/name).read_text()
    j[name] = dict(mentions_reference_labels='reference_labels' in text,
                   mentions_label_fields=bool(re.search(r"approved_evidence|required_evidence|reference_answer", text)))
out['J_label_isolation'] = j

(Path(__file__).parent/'audit_checks_output.json').write_text(json.dumps(out, indent=1, default=str)+'\n')

print('A identity checks all true:', all(a.values()), {k: v for k, v in a.items() if not v})
print('B state replay rows:', b['rows'], 'qwen mismatches:', b['qwen_state_mismatches'],
      'gemini mismatches:', b['gemini_state_mismatches'], 'token mismatches:', b['token_mismatches'])
print('C answer-contract replay rows:', c['rows'], 'mismatches:', c['mismatches'],
      'menu numbering errors:', c['menu_numbering_errors'], 'image list errors:', c['image_list_errors'])
print('D citation-valid counts:', json.dumps(out['D_citation_valid_counts']))
print('E FIFO delayed menus:', e['fifo_delayed_menus'])
print('E structured delayed menus:', e['structured_delayed_menus'])
print('E one-turn candidate tokens (serialized, rendered):', e['one_turn_candidate_tokens'])
print('E turns present in memory before answering:', [x for x in e['turns_present_before'] if x[2] >= 4])
print('E retained image chunks before answering:', sorted({(x[2], tuple(x[3])) for x in e['retained_image_chunks_vs_turn']}))
print('F first-option bias:', out['F_first_option_bias']['first_correct'], '/', out['F_first_option_bias']['forced_choice_items'])
print('G trivial baseline:', json.dumps(out['G_trivial_baseline_using_archived_menus']))
print('H selector/decoding:', json.dumps(out['H_selector_and_decoding'], default=str))
print('I cases:', json.dumps(out['I_cases'], ensure_ascii=False))
print('J label isolation:', json.dumps(j))
