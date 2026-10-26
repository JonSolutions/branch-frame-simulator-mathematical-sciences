"""Independent invariant probe for the reference dual basis."""
import importlib.util, pathlib, random
src=pathlib.Path(__file__).resolve().parents[2]/'solution/ref_engine.py'
s=importlib.util.spec_from_file_location('reference',src)
r=importlib.util.module_from_spec(s);s.loader.exec_module(r)

def invariant(frame):
    n=frame.n;rows=frame.rows
    assert len(rows)==2*n
    for i,a in enumerate(rows):
        assert a.p%2 == ((a.x&a.z).bit_count()%2), (n,i,'Hermitian')
        for j,b in enumerate(rows):
            target = int((i<n and j==n+i) or (j<n and i==n+j))
            assert a.anti(b)==target,(n,i,j,'pairing')

def mixed_invariant(frame):
    n=frame.n; rows=frame.rows
    assert 0<=len(rows)<=n
    basis=set()
    echelon={}
    for row in rows:
        assert row.p%2 == ((row.x&row.z).bit_count()%2), 'non-Hermitian mixed row'
        assert all(not row.anti(other) for other in rows), 'noncommuting group'
        v=row.x | (row.z<<n)
        while v:
            p=v.bit_length()-1
            if p not in echelon:echelon[p]=v;break
            v^=echelon[p]
        assert v,'rank deficient mixed generator list'

def run():
    total=0
    for n in (1,2,3,7,17,32):
        rng=random.Random(1700+n)
        state=r.Frame(n)
        invariant(state)
        for step in range(350):
            kind=rng.randrange(12)
            if kind < 7:
                name=rng.choice(['h','s','sdg','x','z','cx','cz','swap']) if n>1 else rng.choice(['h','s','sdg','x','z'])
                if name in ('cx','cz','swap'):
                    aa,bb=rng.sample(range(n),2)
                    op={'name':name,**({'a':aa,'b':bb} if name=='swap' else {'c':aa,'t':bb})}
                else:op={'name':name,'q':rng.randrange(n)}
                state.gate(op)
            else:
                word=['I']*n
                for j in range(n):
                    if rng.random()<0.1:word[j]=rng.choice('XYZ')
                word[rng.randrange(n)]=rng.choice('XYZ')
                p=r.parse_pauli(''.join(word))
                if kind>=10:
                    if not isinstance(state,r.MixedFrame):state=r.MixedFrame(state)
                    state.dephase(p)
                else:
                    bit,certain=state.measure(p,rng.randrange(2))
                    assert state.expectation(p)==(1 if bit==0 else -1)
            if isinstance(state,r.MixedFrame):mixed_invariant(state)
            else:invariant(state)
            total+=1
    print('pure dual and mixed-rank invariants passed after',total,'state transitions on n=1,2,3,7,17,32')
if __name__=='__main__':run()
