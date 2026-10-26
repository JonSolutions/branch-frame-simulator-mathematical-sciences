"""Reproducible unread-measurement corpus, including branch snapshots of mixed states."""
import json,random,pathlib,sys
from generate_corpus import trace,pauli
ROOT=pathlib.Path(__file__).resolve().parents[2]
OUT=ROOT/'tests/corpus'

def weave(seed,n,steps,cap):
    old=trace(seed,n,steps)
    r=random.Random(seed^0xDEEFA5E)
    inserts=set(r.sample(range(len(old['ops'])),min(cap,len(old['ops']))))
    program=[]
    for i,op in enumerate(old['ops']):
        if i in inserts:
            b=op.get('branch',op.get('from','root'))
            program.append({'kind':'dephase','branch':b,'pauli':pauli(r,n,.25 if n<=6 else .05)})
        program.append(op)
    return {'n':n,'ops':program}

def generate():
    settings={
      'dephase-small.jsonl':[(0xD23000+i,[1,2,3,4,5,6][i%6],63+(i%7)*6,1+(i%3)) for i in range(120)],
      'dephase-medium.jsonl':[(0xD33000+i,[8,16,24,40][i%4],180+(i%7)*25,5+(i%12)) for i in range(95)],
      'dephase-large.jsonl':[(0xD44000+i,[64,96,128][i%3],640+(i%5)*120,50+(i%8)*5) for i in range(12)],
    }
    for file,records in settings.items():
        with (OUT/file).open('w') as f:
            for seed,n,steps,cap in records:
                f.write(json.dumps(weave(seed,n,steps,cap),sort_keys=True,separators=(',',':'))+'\n')
        print(file,(OUT/file).stat().st_size,'bytes')
if __name__=='__main__':generate()
