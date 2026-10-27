"""Untrained, bounded evidence-linked retention. No labels, archive, or model calls."""
import json
import math
import re


def normal(value):
    return ' '.join(value.lower().split())


class StructuredMemory:
    def __init__(self, state=None):
        self.records = list((state or {}).get('records', []))

    def state(self):
        return {'version': 1, 'records': self.records}

    def render(self):
        return json.dumps(self.state(), separators=(',', ':'), sort_keys=True)

    def prompt(self):
        lines = []
        for r in self.records:
            if r['kind'] == 'name':
                lines.append(f"USER turn {r['turn']}: named {r['entity']} {r['name']}.")
            elif r['kind'] == 'rename':
                lines.append(f"USER correction turn {r['turn']}: renamed {r['old']} to {r['new']} for {r['entity']}; previous name {r['old']}, current name {r['new']}.")
            elif r['kind'] == 'event':
                lines.append(f"{r['source'].upper()} turn {r['turn']}, chunk {r['chunk']}: {r['entity']} shifted {r['direction']}; source frames {r['frames'][0]} to {r['frames'][1]}; screen-relative only.")
            elif r['kind'] == 'conflict':
                lines.append('UNRESOLVED USER CONFLICT: '+json.dumps(r,sort_keys=True))
            else:
                lines.append(f"UNVERIFIED ASSISTANT REPORTED turn {r['turn']}: {r['text']}")
        return '\n'.join(lines)

    def bound(self, count, query='', cap=512):
        requested = {int(v) for v in re.findall(r'\bchunk\s+(\d+)\b', query, re.I)}
        def score(r):
            priority = {'conflict': 1000, 'rename': 100, 'name': 95, 'event': 70, 'reported': 10}[r['kind']]
            if r['kind'] == 'event' and r['chunk'] in requested:
                priority += 40
            return (-priority, -r['turn'], r['id'])
        selected = []
        for record in sorted(self.records, key=score):
            candidate = sorted(selected+[record], key=lambda r:(r['turn'], r['id']))
            text = json.dumps({'version':1, 'records':candidate}, separators=(',', ':'), sort_keys=True)
            view = StructuredMemory({'records':candidate}).prompt()
            if count(text) <= cap and count(view) <= cap:
                selected = candidate
        self.records = sorted(selected, key=lambda r:(r['turn'], r['id']))
        if count(self.render()) > cap or count(self.prompt()) > cap:
            raise ValueError('Memory header cannot fit token cap')

    def resolve(self, alias):
        targets = set()
        for record in self.records:
            if record['kind'] == 'name' and normal(record['name']) == normal(alias):
                targets.add(record['entity'])
            if record['kind'] == 'rename' and normal(alias) in {normal(record['old']), normal(record['new'])}:
                targets.add(record['entity'])
        return targets

    def current_alias(self, entity):
        relevant = [r for r in self.records if r.get('entity') == entity and r['kind'] in ['name','rename']]
        if any(r['kind']=='conflict' and entity in r.get('entities',[]) for r in self.records):
            return None
        if not relevant:
            return None
        last = max(relevant, key=lambda r:r['turn'])
        return last.get('new',last.get('name'))

    def ingest(self, turn, answer):
        """Apply atomically: invalid evidence cannot leave a partially updated alias state."""
        candidate = StructuredMemory(self.state())
        candidate._ingest(turn, answer)
        self.records = candidate.records

    def _ingest(self, turn, answer):
        """Ingest only this observed chunk/user turn; generated answers cannot create facts."""
        number = turn['turn']
        obs = turn['observations']
        entity = normal(obs['subject'])
        q = turn['question']
        source = 'checked_observation' if obs.get('source') == 'oracle_perception_checked_annotations' else 'model_observation'
        declaration = re.match(r'^Call\s+(?:the\s+)?(.+?)\s+([A-Za-z][\w-]{0,63})[.!]',q)
        if declaration and normal(declaration.group(1)) == entity:
            alias = declaration.group(2)
            others = self.resolve(alias)-{entity}
            if others:
                self.records.append(dict(id=f'u{number}',kind='conflict',turn=number,
                                         entities=sorted(others|{entity}),alias=alias,source=f'user:{number}'))
            else:
                self.records.append(dict(id=f'u{number}',kind='name',turn=number,
                                         entity=entity,name=alias,source=f'user:{number}'))
        rename = re.match(r'^(?:Correction to our labels:\s*)?[Rr]ename\s+([A-Za-z][\w-]{0,63})\s+to\s+([A-Za-z][\w-]{0,63})\b',q)
        if rename:
            old,new = rename.groups()
            targets = self.resolve(old)
            collision = self.resolve(new)-targets
            if len(targets) != 1 or collision:
                self.records.append(dict(id=f'u{number}',kind='conflict',turn=number,
                                         entities=sorted(targets|collision),alias=old,
                                         proposed=new,source=f'user:{number}'))
            else:
                self.records.append(dict(id=f'u{number}',kind='rename',turn=number,
                                         entity=next(iter(targets)),old=old,new=new,source=f'user:{number}'))
        event = obs.get('derived_event')
        if event:
            if normal(event['subject']) != entity:
                raise ValueError('Event subject contradicts observation subject')
            frames = event['source_frames']
            by_frame = {r['source_frame']:r for r in obs['records']}
            observed = {int(path.rsplit('/',1)[-1].split('.')[0]) for path in turn['frames']}
            if len(frames)!=2 or frames!=sorted(set(frames)) or not set(frames)<=observed or not set(frames)<=set(by_frame):
                raise ValueError('Event lacks observed source-frame support')
            delta = by_frame[frames[-1]]['screen_center_x']-by_frame[frames[0]]['screen_center_x']
            if not math.isclose(delta,event['delta_x_pixels'],abs_tol=1e-6):
                raise ValueError('Event delta contradicts checked coordinates')
            expected = 'screen-right' if delta>=8 else 'screen-left' if delta<=-8 else 'below 8-pixel diagnostic threshold'
            if event['screen_direction'] != expected:
                raise ValueError('Direction contradicts source observations')
            self.records.append(dict(id=f'e{number}',kind='event',turn=number,
                                     entity=entity,chunk=turn['chunk'],frames=frames,
                                     direction=expected,source=source))
        self.records.append(dict(id=f'a{number}',kind='reported',turn=number,
                                 text=answer,source=f'assistant:{number}'))

