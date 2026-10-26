"""Dual-frame Clifford simulator. Reference material: solution container only."""
from __future__ import annotations

class Pauli:
    __slots__ = ('x', 'z', 'p')
    def __init__(self, x=0, z=0, p=0):
        self.x, self.z, self.p = x, z, p % 4
    def copy(self):
        return Pauli(self.x, self.z, self.p)
    def mul(self, b):
        return Pauli(self.x ^ b.x, self.z ^ b.z,
                     (self.p + b.p + 2 * ((self.z & b.x).bit_count() & 1)) % 4)
    def anti(self, b):
        return ((self.x & b.z).bit_count() + (self.z & b.x).bit_count()) & 1
    def h(self, q):
        bit = 1 << q
        x = bool(self.x & bit)
        z = bool(self.z & bit)
        if x and z:
            self.p = (self.p + 2) % 4
        if x != z:
            self.x ^= bit
            self.z ^= bit
    def s(self, q, inverse=False):
        bit = 1 << q
        if self.x & bit:
            self.p = (self.p + (3 if inverse else 1)) % 4
            self.z ^= bit
    def cx(self, c, t):
        cb, tb = 1 << c, 1 << t
        if self.x & cb:
            self.x ^= tb
        if self.z & tb:
            self.z ^= cb
    def signflip(self):
        self.p = (self.p + 2) % 4
    def is_same_bits(self, b):
        return self.x == b.x and self.z == b.z

def parse_pauli(word):
    x = z = p = 0
    for q, c in enumerate(word):
        if c in ('X', 'Y'): x |= 1 << q
        if c in ('Z', 'Y'): z |= 1 << q
        if c == 'Y': p += 1
    return Pauli(x,z,p)

class Frame:
    """The first n rows form the dual basis, the other n the stabilizer basis."""
    def __init__(self, n):
        self.n = n
        self.rows = [Pauli(x=1 << q) for q in range(n)] + [Pauli(z=1 << q) for q in range(n)]
    def clone(self):
        a = Frame.__new__(Frame)
        a.n = self.n
        a.rows = [r.copy() for r in self.rows]
        return a
    def gate(self, op):
        kind = op['name']
        q = op.get('q')
        if kind == 'h':
            for r in self.rows: r.h(q)
        elif kind in ('s', 'sdg'):
            for r in self.rows: r.s(q, kind == 'sdg')
        elif kind == 'x':
            for r in self.rows:
                if r.z & (1 << q): r.signflip()
        elif kind == 'z':
            for r in self.rows:
                if r.x & (1 << q): r.signflip()
        elif kind == 'cx':
            for r in self.rows: r.cx(op['c'], op['t'])
        elif kind == 'cz':
            t = op['t']
            for r in self.rows: r.h(t)
            for r in self.rows: r.cx(op['c'], t)
            for r in self.rows: r.h(t)
        elif kind == 'swap':
            a, b = op['a'], op['b']
            if a != b:
                for r in self.rows:
                    r.cx(a,b); r.cx(b,a); r.cx(a,b)
        else: raise ValueError('unsupported gate: '+kind)
    def expectation(self, obs):
        if any(r.anti(obs) for r in self.rows[self.n:]):
            return 0
        product = Pauli()
        for i in range(self.n):
            if self.rows[i].anti(obs):
                product = product.mul(self.rows[self.n + i])
        if not product.is_same_bits(obs):
            raise AssertionError('broken dual frame')
        delta = (product.p - obs.p) % 4
        if delta not in (0, 2):
            raise AssertionError('broken Hermitian phase')
        return 1 if delta == 0 else -1
    def measure(self, obs, coin):
        pivot = next((i for i in range(self.n, 2*self.n) if self.rows[i].anti(obs)), None)
        if pivot is None:
            return (0 if self.expectation(obs) == 1 else 1), True
        old = self.rows[pivot].copy()
        for i,r in enumerate(self.rows):
            if i != pivot and i != pivot - self.n and r.anti(obs):
                self.rows[i] = r.mul(old)
        self.rows[pivot - self.n] = old
        selected = obs.copy()
        if coin: selected.signflip()
        self.rows[pivot] = selected
        return coin, False


class MixedFrame:
    """Variable-rank stabilizer code after an unread Pauli observation.

    Its signed commuting generators describe the normalized projector onto
    a 2**(n-rank) dimensional subspace, not one arbitrarily sampled ket.
    """
    def __init__(self, pure):
        self.n = pure.n
        self.rows = [p.copy() for p in pure.rows[pure.n:]]
    def clone(self):
        a = MixedFrame.__new__(MixedFrame)
        a.n = self.n
        a.rows = [p.copy() for p in self.rows]
        return a
    def gate(self, op):
        # Gate conjugations are identical on independent commuting generators.
        kind=op['name'];q=op.get('q')
        for r in self.rows:
            if kind=='h':r.h(q)
            elif kind=='s':r.s(q)
            elif kind=='sdg':r.s(q,True)
            elif kind=='x':
                if r.z & (1<<q):r.signflip()
            elif kind=='z':
                if r.x & (1<<q):r.signflip()
            elif kind=='cx':r.cx(op['c'],op['t'])
            elif kind=='cz':
                r.h(op['t']);r.cx(op['c'],op['t']);r.h(op['t'])
            elif kind=='swap':
                if op['a']!=op['b']:
                    a,b=op['a'],op['b'];r.cx(a,b);r.cx(b,a);r.cx(a,b)
            else:raise ValueError(kind)
    def expectation(self, obs):
        # Unlike a pure tableau, commuting with every generator is insufficient:
        # a rank-deficient projector admits many unsigned logical Paulis.
        # Reduce the signed observable against a fresh Hermitian row echelon.
        basis={}
        for row in self.rows:
            v=row.copy()
            while v.x or v.z:
                high=(v.x | (v.z<<self.n)).bit_length()-1
                if high not in basis:
                    basis[high]=v
                    break
                v=v.mul(basis[high])
            else:
                raise AssertionError('dependent mixed-state generators')
        remainder=obs.copy()
        while remainder.x or remainder.z:
            high=(remainder.x | (remainder.z<<self.n)).bit_length()-1
            if high not in basis:return 0
            remainder=remainder.mul(basis[high])
        if remainder.p not in (0,2):raise AssertionError('non-Hermitian residual')
        return 1 if remainder.p==0 else -1
    def measure(self, obs, coin):
        bad=[i for i,row in enumerate(self.rows) if row.anti(obs)]
        if bad:
            pivot=bad[0];pr=self.rows[pivot]
            for i in bad[1:]:self.rows[i]=self.rows[i].mul(pr)
            selected=obs.copy()
            if coin:selected.signflip()
            self.rows[pivot]=selected
            return coin,False
        sign=self.expectation(obs)
        if sign:return (0 if sign>0 else 1),True
        selected=obs.copy()
        if coin:selected.signflip()
        if len(self.rows)>=self.n:raise AssertionError('rank overflow')
        self.rows.append(selected)
        return coin,False
    def dephase(self, obs):
        bad=[i for i,row in enumerate(self.rows) if row.anti(obs)]
        if not bad:return
        pivot=bad[0];pr=self.rows[pivot]
        for i in bad[1:]:self.rows[i]=self.rows[i].mul(pr)
        self.rows.pop(pivot)

class Branch:
    def __init__(self, frame, classical=None):
        self.frame = frame
        self.classical = dict(classical or {})
    def clone(self):
        return Branch(self.frame.clone(), self.classical.copy())

def execute(program):
    n = program['n']
    if not 1 <= n <= 128: raise ValueError('unsupported register length')
    branches = {'root': Branch(Frame(n))}
    saves = {}
    events = []
    for op in program['ops']:
        kind = op['kind']
        if kind == 'fork':
            if op['to'] in branches: raise ValueError('branch already exists')
            branches[op['to']] = branches[op['from']].clone()
            continue
        branch_name = op.get('branch', 'root')
        b = branches[branch_name]
        if kind == 'save':
            saves[(branch_name, op['tag'])] = Branch(b.frame.clone(), {})
        elif kind == 'load':
            branches[branch_name] = saves[(branch_name, op['tag'])].clone()
        elif kind == 'dephase':
            if not isinstance(b.frame, MixedFrame): b.frame = MixedFrame(b.frame)
            b.frame.dephase(parse_pauli(op['pauli']))
        elif kind == 'gate':
            b.frame.gate(op)
        elif kind == 'guard':
            if b.classical[op['slot']] == op['equals']:
                b.frame.gate(op['gate'])
        elif kind in ('measure', 'reset'):
            obs = parse_pauli(op['pauli']) if kind == 'measure' else parse_pauli(''.join('Z' if q == op['q'] else 'I' for q in range(n)))
            bit, certain = b.frame.measure(obs, op['coin'])
            if kind == 'measure':
                b.classical[op['slot']] = bit
                events.append({'branch': branch_name, 'id':op['id'], 'kind':'measure', 'bit':bit, 'certain':certain})
            else:
                if bit: b.frame.gate({'name':'x','q':op['q']})
                if 'slot' in op: b.classical[op['slot']] = bit
                events.append({'branch':branch_name,'id':op['id'],'kind':'reset','bit':bit,'certain':certain})
        elif kind == 'expect':
            value = b.frame.expectation(parse_pauli(op['pauli']))
            events.append({'branch':branch_name,'id':op['id'],'kind':'expect','value':value})
        elif kind == 'inspect':
            events.append({'branch':branch_name,'id':op['id'],'kind':'inspect','classical':dict(sorted(b.classical.items()))})
        else: raise ValueError('unsupported operation: '+kind)
    return events
