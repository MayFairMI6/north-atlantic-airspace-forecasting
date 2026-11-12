"""Explicit user-fact resolution and bounded source parsing, without label access."""
import re

def resolve(question,dialogue):
 match=re.match(r'Before the correction, what did we call (\w+), and in which turn did we introduce that name\? Also recall that original scene: (.*)',question)
 if not match:return None, re.sub(r'^(?:For this conversation, call the first scene \w+\.|Call the scene from our previous exchange \w+\.|Correction to our labels: rename \w+ to \w+\.)\s*','',question)
 target,visual=match.groups();renames=[];names=[]
 for d in dialogue:
  m=re.fullmatch(r'Correction to our labels: rename (\w+) to (\w+)\.',d['text'])
  if m and m[2]==target:renames.append((m[1],d['turn']))
  m=re.fullmatch(r'(?:For this conversation, call the first scene|Call the scene from our previous exchange) (\w+)\.',d['text'])
  if m:names.append((m[1],d['turn']))
 if len(renames)!=1:return dict(original_name='unknown',introduced_turn=None,evidence_user_turns=[]),visual
 old,rt=renames[0];intro=[t for n,t in names if n==old and t<rt]
 if len(intro)!=1:return dict(original_name=old,introduced_turn=None,evidence_user_turns=[rt]),visual
 return dict(original_name=old,introduced_turn=intro[0],evidence_user_turns=[intro[0],rt]),visual

def sources(text,menu):
 text=text.strip()
 if text.lower()=='unknown':return [],'abstained'
 if not re.fullmatch(r'S\d+(?:\s*,\s*S\d+)?',text):return [],'invalid_format'
 ids=[int(n) for n in re.findall(r'\d+',text)]
 if len(set(ids))!=len(ids) or any(i not in menu for i in ids):return [],'unavailable'
 return [menu[i] for i in ids],'available_unverified'
