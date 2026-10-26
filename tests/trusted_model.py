"""Independent generator-space model for sealed grading.

This model deliberately has no dual stabilizer basis. It solves membership
in the row span afresh for each observable and reconstructs measurement signs.
It shares a mathematical specification, not the reference algorithm.
"""
from __future__ import annotations

def word_tuple(word):
    xx=zz=phase=0
    for bit,letter in enumerate(word):
        if letter in 'XY': xx |= 1<<bit
        if letter in 'ZY': zz |= 1<<bit
        if letter=='Y': phase+=1
    return (xx,zz,phase%4)

def product(a,b):
    ax,az,ap=a;bx,bz,bp=b
    return (ax^bx,az^bz,(ap+bp+2*((az&bx).bit_count()&1))%4)

def anticommutes(a,b):
    return (((a[0]&b[1]).bit_count()+(a[1]&b[0]).bit_count())&1)!=0

def flip(a): return (a[0],a[1],(a[2]+2)%4)

def transform(a,gate):
    x,z,p=a
    name=gate['name']; q=gate.get('q',0); bit=1<<q
    if name=='h':
        if x&bit and z&bit: p+=2
        if bool(x&bit)!=bool(z&bit): x^=bit;z^=bit
    elif name in ('s','sdg'):
        if x&bit: z^=bit;p+=1 if name=='s' else 3
    elif name=='x':
        if z&bit: p+=2
    elif name=='z':
        if x&bit: p+=2
    elif name=='cx':
        c,t=1<<gate['c'],1<<gate['t']
        if x&c: x^=t
        if z&t: z^=c
    elif name=='cz':
        x,z,p=transform((x,z,p),{'name':'h','q':gate['t']})
        x,z,p=transform((x,z,p),{'name':'cx','c':gate['c'],'t':gate['t']})
        x,z,p=transform((x,z,p),{'name':'h','q':gate['t']})
    elif name=='swap':
        aa,bb=gate['a'],gate['b']
        if aa!=bb:
            for v in ('a','b','a'):
                c,t=(aa,bb) if v=='a' else (bb,aa)
                x,z,p=transform((x,z,p),{'name':'cx','c':c,'t':t})
    else: raise ValueError(name)
    return (x,z,p%4)

class Generators:
    def __init__(self,n):
        self.n=n
        self.rows=[(0,1<<i,0) for i in range(n)]
    def clone(self):
        a=Generators.__new__(Generators);a.n=self.n;a.rows=self.rows[:];return a
    def gate(self,g):
        self.rows=[transform(row,g) for row in self.rows]
    def expect(self,m):
        # An observable outside the stabilizer span has zero expectation.
        # The coefficient basis is recomputed for each query, independently
        # of any measurement tableau or cached pivot index.
        basis={}
        for i,(x,z,p) in enumerate(self.rows):
            v=x|(z<<self.n);c=1<<i
            while v:
                k=v.bit_length()-1
                if k not in basis:
                    basis[k]=(v,c);break
                v^=basis[k][0];c^=basis[k][1]
            if not v: raise AssertionError('dependent stabilizer generators')
        v=m[0]|(m[1]<<self.n);coeff=0
        while v:
            k=v.bit_length()-1
            if k not in basis: return 0
            v^=basis[k][0];coeff^=basis[k][1]
        v=(0,0,0)
        for i,row in enumerate(self.rows):
            if coeff>>i&1: v=product(v,row)
        if v[:2] != m[:2]:raise AssertionError('oracle span mismatch')
        diff=(v[2]-m[2])%4
        if diff not in (0,2): raise AssertionError('non-Hermitian oracle relation')
        return 1 if diff==0 else -1
    def measure(self,m,coin):
        bad=[i for i,r in enumerate(self.rows) if anticommutes(r,m)]
        if not bad:
            s=self.expect(m)
            if s==0:
                self.rows.append(m if coin==0 else flip(m))
                return coin,False
            return (0 if s>0 else 1),True
        pivot=bad[0];pr=self.rows[pivot]
        for i in bad[1:]:self.rows[i]=product(self.rows[i],pr)
        self.rows[pivot]=m if coin==0 else flip(m)
        return coin,False
    def dephase(self,m):
        bad=[i for i,row in enumerate(self.rows) if anticommutes(row,m)]
        if not bad:return
        pivot=bad[0];pr=self.rows[pivot]
        for i in bad[1:]:self.rows[i]=product(self.rows[i],pr)
        self.rows.pop(pivot)

def execute(program):
    n=program['n'];branches={'root':(Generators(n),{})};saves={};answer=[]
    for op in program['ops']:
        kind=op['kind']
        if kind=='fork':
            r,cl=branches[op['from']];branches[op['to']]=(r.clone(),cl.copy());continue
        branch=op.get('branch','root');r,cl=branches[branch]
        if kind=='save': saves[branch,op['tag']]=(r.clone(),cl.copy())
        elif kind=='load':
            sr,sc=saves[branch,op['tag']];branches[branch]=(sr.clone(),sc.copy())
        elif kind=='dephase':r.dephase(word_tuple(op['pauli']))
        elif kind=='gate':r.gate(op)
        elif kind=='guard':
            if cl[op['slot']]==op['equals']:r.gate(op['gate'])
        elif kind in ('measure','reset'):
            pauli=op['pauli'] if kind=='measure' else 'I'*op['q']+'Z'+'I'*(n-op['q']-1)
            bit,certain=r.measure(word_tuple(pauli),op['coin'])
            if kind=='reset' and bit:r.gate({'name':'x','q':op['q']})
            if 'slot' in op:cl[op['slot']]=bit
            answer.append(dict(branch=branch,id=op['id'],kind=kind,bit=bit,certain=certain))
        elif kind=='expect':
            answer.append(dict(branch=branch,id=op['id'],kind=kind,value=r.expect(word_tuple(op['pauli']))))
        elif kind=='inspect':
            answer.append(dict(branch=branch,id=op['id'],kind=kind,classical=dict(sorted(cl.items()))))
        else:raise ValueError(kind)
    return answer
