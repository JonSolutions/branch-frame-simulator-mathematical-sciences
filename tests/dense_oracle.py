"""A separate Schrödinger-picture oracle (small circuits only).
It applies physical matrices to complex amplitude arrays, independently
of the stabilizer and symplectic-frame implementations.
"""
from __future__ import annotations
from math import sqrt
from fractions import Fraction

def action(state,word):
    x=z=p=0
    for q,c in enumerate(word):
        if c in 'XY':x|=1<<q
        if c in 'ZY':z|=1<<q
        if c=='Y':p+=1
    phase=(1j)**p
    out=[0j]*len(state)
    for i,v in enumerate(state):
        out[i^x]+=phase*((-1)**((i&z).bit_count()))*v
    return out

def expectation(state,word):
    acted=action(state,word)
    a=sum(v.conjugate()*w for v,w in zip(state,acted)).real
    # Clifford stabilizer measurements always have one of these values.
    for val in (-1,0,1):
        if abs(a-val)<1e-7:return val
    raise AssertionError('unphysical small-state expectation '+str(a))

class Dense:
    def __init__(self,n):
        self.n=n;self.a=[0j]*(1<<n);self.a[0]=1+0j
    def clone(self):
        other=Dense.__new__(Dense);other.n=self.n;other.a=self.a[:];return other
    def gate(self,g):
        n=self.n; a=self.a; name=g['name'];q=g.get('q',0)
        if name in ('h','s','sdg','x','z'):
            b=1<<q
            if name=='h':
                for i in range(1<<n):
                    if not (i&b):
                        a0,a1=a[i],a[i|b]
                        a[i]=(a0+a1)/sqrt(2);a[i|b]=(a0-a1)/sqrt(2)
            elif name in ('s','sdg'):
                phase=1j if name=='s' else -1j
                for i in range(1<<n):
                    if i&b:a[i]*=phase
            elif name=='x':
                for i in range(1<<n):
                    if not i&b:a[i],a[i|b]=a[i|b],a[i]
            elif name=='z':
                for i in range(1<<n):
                    if i&b:a[i]=-a[i]
        elif name in ('cx','cz','swap'):
            c,t=(g['c'],g['t']) if name in ('cx','cz') else (g['a'],g['b'])
            cb,tb=1<<c,1<<t
            if name=='cz':
                for i in range(1<<n):
                    if i&cb and i&tb:a[i]=-a[i]
            elif name=='cx':
                for i in range(1<<n):
                    if (i&cb) and not (i&tb):a[i],a[i|tb]=a[i|tb],a[i]
            elif cb!=tb:
                for i in range(1<<n):
                    if bool(i&cb)!=bool(i&tb) and not i&cb:
                        j=i^cb^tb;a[i],a[j]=a[j],a[i]
        else:raise ValueError(name)
    def expect(self,word):
        return expectation(self.a,word)
    def measure(self,word,coin):
        expect=expectation(self.a,word)
        if expect:return (0 if expect==1 else 1),True
        applied=action(self.a,word);sgn=1 if coin==0 else -1
        self.a=[(v+sgn*w)/sqrt(2) for v,w in zip(self.a,applied)]
        return coin,False

class Ensemble:
    """Schroedinger-picture mixed-state oracle as a weighted ket ensemble.

    This is deliberately exponential in the number of unread measurements;
    it is used only for small independently validated cases.
    """
    def __init__(self, initial):
        self.states=[(Fraction(1),initial.clone())]
    def clone(self):
        a=Ensemble.__new__(Ensemble)
        a.states=[(w,v.clone()) for w,v in self.states]
        return a
    def expect(self,word):
        value=sum((w*v.expect(word) for w,v in self.states),Fraction())
        if value.denominator != 1 or value.numerator not in (-1,0,1):
            raise AssertionError('mixed stabilizer Pauli expectation is not integral')
        return int(value)
    def gate(self,g):
        for _,state in self.states:state.gate(g)
    def measure(self,word,coin):
        ex=self.expect(word)
        bit=(0 if ex==1 else 1) if ex else coin
        sign=1 if bit==0 else -1
        updated=[]
        for weight,state in self.states:
            local=state.expect(word)
            if local==sign:
                updated.append((weight,state.clone()))
            elif local==0:
                projected=state.clone()
                assert projected.measure(word,bit)==(bit,False)
                updated.append((weight/2,projected))
        total=sum((w for w,_ in updated),Fraction())
        assert total==(Fraction(1) if ex else Fraction(1,2)),(ex,total)
        self.states=[(w/total,state) for w,state in updated]
        return bit,bool(ex)
    def dephase(self,word):
        expanded=[]
        for weight,state in self.states:
            if state.expect(word):
                expanded.append((weight,state))
            else:
                for bit in (0,1):
                    projected=state.clone()
                    assert projected.measure(word,bit)==(bit,False)
                    expanded.append((weight/2,projected))
        self.states=expanded

def execute(p):
    n=p['n']
    if n>7:raise ValueError('dense oracle is small only')
    branches={'root':(Dense(n),{})};snap={};out=[]
    for op in p['ops']:
        k=op['kind']
        if k=='fork':
            d,c=branches[op['from']];branches[op['to']]=(d.clone(),c.copy());continue
        b=op.get('branch','root');d,c=branches[b]
        if k=='save':snap[b,op['tag']]=(d.clone(),c.copy())
        elif k=='load':
            sd,sc=snap[b,op['tag']];branches[b]=(sd.clone(),sc.copy())
        elif k=='dephase':
            if isinstance(d,Dense):d=Ensemble(d);branches[b]=(d,c)
            d.dephase(op['pauli'])
        elif k=='gate':d.gate(op)
        elif k=='guard':
            if c[op['slot']]==op['equals']:d.gate(op['gate'])
        elif k in ('measure','reset'):
            word=op['pauli'] if k=='measure' else 'I'*op['q']+'Z'+'I'*(n-op['q']-1)
            bit,certain=d.measure(word,op['coin'])
            if k=='reset' and bit:d.gate({'name':'x','q':op['q']})
            if 'slot' in op:c[op['slot']]=bit
            out.append(dict(branch=b,id=op['id'],kind=k,bit=bit,certain=certain))
        elif k=='expect':out.append(dict(branch=b,id=op['id'],kind=k,value=d.expect(op['pauli'])))
        elif k=='inspect':out.append(dict(branch=b,id=op['id'],kind=k,classical=dict(sorted(c.items()))))
        else:raise ValueError(k)
    return out
