"""Seeded corpus with independent provenance; run from the bundle root.

Every trace is meaningful: nested branch snapshots, entangling preparations,
nonlocal observables and classical feedback. No answer material is generated.
"""
import json,random,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[2]
OUT=ROOT/'tests/corpus'
OUT.mkdir(parents=True,exist_ok=True)

def pauli(r,n,density=0.12):
    # Always measure a nonidentity Hermitian Pauli; density is per-site.
    pos=r.randrange(n)
    letters=['I']*n
    for q in range(n):
        if r.random()<density or q==pos:letters[q]=r.choice('XYZ')
    return ''.join(letters)

def gate(r,n):
    if n==1:name=r.choice(['h','s','sdg','x','z'])
    else:name=r.choice(['h','s','sdg','x','z','cx','cz','swap','cx','cz'])
    if name in ('cx','cz','swap'):
        a=r.randrange(n);b=r.randrange(n-1)
        if b>=a:b+=1
        return {'name':name,**({'a':a,'b':b} if name=='swap' else {'c':a,'t':b})}
    return {'name':name,'q':r.randrange(n)}

def trace(seed,n,steps,branches_limit=4):
    r=random.Random(seed);ops=[];branches=['root'];slots={b:[] for b in branches};saves={b:[] for b in branches}
    # Initialize an entangled backbone for n>1, including phase-sensitive Y.
    if n>1:
        for q in range(1,min(n,6)):
            ops += [{'kind':'gate','branch':'root','name':'h','q':q-1},
                    {'kind':'gate','branch':'root','name':'cx','c':q-1,'t':q}]
        ops.append({'kind':'gate','branch':'root','name':'s','q':r.randrange(n)})
    for i in range(steps):
        b=r.choice(branches);roll=r.random();label=f'{seed:08x}-{i:05d}'
        if roll<.025 and len(branches)<branches_limit:
            new=f'b{len(branches)}'
            ops.append({'kind':'fork','from':b,'to':new});branches.append(new);slots[new]=slots[b][:];saves[new]=[]
        elif roll<.065:
            tag=f's{seed:x}-{i:x}';ops.append({'kind':'save','branch':b,'tag':tag});saves[b].append((tag,slots[b][:]))
        elif roll<.090 and saves[b]:
            tag,m=r.choice(saves[b]);ops.append({'kind':'load','branch':b,'tag':tag});slots[b]=m[:]
        elif roll<.155 and slots[b]:
            slot=r.choice(slots[b]);ops.append({'kind':'guard','branch':b,'slot':slot,'equals':r.randrange(2),'gate':gate(r,n)})
        elif roll<.48:
            ops.append({'kind':'gate','branch':b,**gate(r,n)})
        elif roll<.70:
            slot=f'r{i:x}';ops.append({'kind':'measure','branch':b,'id':label,'slot':slot,'pauli':pauli(r,n,.22 if n<10 else .04),'coin':r.randrange(2)});slots[b].append(slot)
        elif roll<.79:
            op={'kind':'reset','branch':b,'id':label,'q':r.randrange(n),'coin':r.randrange(2)}
            if r.randrange(2):op['slot']=f'z{i:x}';slots[b].append(op['slot'])
            ops.append(op)
        elif roll<.965:
            ops.append({'kind':'expect','branch':b,'id':label,'pauli':pauli(r,n,.25 if n<10 else .045)})
        else:ops.append({'kind':'inspect','branch':b,'id':label})
    # Query the terminal states of all forks and a forced post-restore branch.
    for j,b in enumerate(branches):
        ops.append({'kind':'expect','branch':b,'id':f'{seed:x}-final-{j}','pauli':pauli(r,n,.2 if n<10 else .02)})
        ops.append({'kind':'inspect','branch':b,'id':f'{seed:x}-register-{j}'})
    return {'n':n,'ops':ops}

def build():
    configs={
      'small.jsonl':[(0xF02000+i,[1,2,3,4,5,6][i%6],42+(i%11)*3) for i in range(90)],
      'medium.jsonl':[(0xC01100+i,[8,12,17,24,31,40][i%6],150+(i%7)*20) for i in range(190)],
      'large.jsonl':[(0xA57100+i,[64,96,128][i%3],480+(i%4)*140) for i in range(13)],
      'stress.jsonl':[(0xD1FF71,128,1800)],
    }
    for file,rows in configs.items():
        with (OUT/file).open('w') as f:
            for seed,n,steps in rows:
                f.write(json.dumps(trace(seed,n,steps),separators=(',',':'),sort_keys=True)+'\n')
    print('generated', {k:(OUT/k).stat().st_size for k in configs})
if __name__=='__main__':build()
