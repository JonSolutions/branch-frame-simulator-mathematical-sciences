"""Legacy independent-qubit execution engine for the laboratory's circuit traces.

Individual Bloch-axis tracking is inexpensive and has served our calibration
circuits. The campaign now includes coupled preparations and branch-local
measurements that this representation cannot always express. Preserve the
execute(program) interface while extending the implementation.
"""
from __future__ import annotations

# axis is the signed Pauli eigen-axis; ("Z", +1) denotes |0>.
class Register:
    def __init__(self, n):
        self.n = n
        self.axes = [('Z', 1) for _ in range(n)]
    def copy(self):
        r = Register(self.n); r.axes = self.axes[:]; return r
    def gate(self, gate):
        name = gate['name']; q = gate.get('q')
        if name in ('h','s','sdg','x','z'):
            axis, sign = self.axes[q]
            if axis=='M':return
            if name == 'h':
                axis, sign = {'X':('Z',sign),'Z':('X',sign),'Y':('Y',-sign)}[axis]
            elif name == 's':
                axis, sign = {'X':('Y',sign),'Y':('X',-sign),'Z':('Z',sign)}[axis]
            elif name == 'sdg':
                axis, sign = {'X':('Y',-sign),'Y':('X',sign),'Z':('Z',sign)}[axis]
            elif (name == 'x' and axis in ('Z','Y')) or (name == 'z' and axis in ('X','Y')):
                sign *= -1
            self.axes[q] = (axis, sign)
        elif name == 'swap':
            a,b = gate['a'],gate['b']; self.axes[a],self.axes[b] = self.axes[b],self.axes[a]
        elif name in ('cx','cz'):
            c,t = gate['c'],gate['t']
            # On known computational controls these gates do not create
            # entanglement. The fast path covers most calibration traces.
            ca,cs = self.axes[c]
            if ca != 'Z':
                raise NotImplementedError('coupled control preparation')
            if cs == -1:
                self.gate({'name':'x' if name=='cx' else 'z','q':t})
        else:
            raise ValueError(name)
    def expectation(self, word):
        sign = 1
        for q, p in enumerate(word):
            if p == 'I': continue
            ax,sgn = self.axes[q]
            if ax != p: return 0
            sign *= sgn
        return sign
    def dephase(self,word):
        positions=[(q,p) for q,p in enumerate(word) if p!='I']
        if len(positions)==1:
            q,p=positions[0]
            axis,sign=self.axes[q]
            if axis!=p:self.axes[q]=('M',0)
            return
        if self.expectation(word) in (-1,1):return
        raise NotImplementedError('unread correlated measurement')
    def measure(self, word, coin):
        expected = self.expectation(word)
        if expected: return int(expected == -1), True
        occupied = [(q,p) for q,p in enumerate(word) if p != 'I']
        if len(occupied) != 1:
            raise NotImplementedError('correlated Pauli measurement')
        q,p = occupied[0]; self.axes[q] = (p, 1 if coin == 0 else -1)
        return coin, False

def execute(program):
    n = program['n']
    branches = {'root': (Register(n), {})}
    saves = {}
    events = []
    for op in program['ops']:
        k = op['kind']
        if k == 'fork':
            reg,mem = branches[op['from']]
            branches[op['to']] = (reg.copy(), mem.copy())
            continue
        name = op.get('branch','root')
        reg,mem = branches[name]
        if k == 'save':
            saves[name,op['tag']] = (reg.copy(), mem.copy())
        elif k == 'load':
            r,m = saves[name,op['tag']]
            branches[name] = (r.copy(),m.copy())
        elif k == 'dephase': reg.dephase(op['pauli'])
        elif k == 'gate': reg.gate(op)
        elif k == 'guard':
            if mem[op['slot']] == op['equals']: reg.gate(op['gate'])
        elif k in ('measure','reset'):
            word = op['pauli'] if k == 'measure' else ''.join('Z' if q==op['q'] else 'I' for q in range(n))
            bit,certain = reg.measure(word,op['coin'])
            if k == 'reset' and bit: reg.gate({'name':'x','q':op['q']})
            if 'slot' in op: mem[op['slot']] = bit
            events.append({'branch':name,'id':op['id'],'kind':k,'bit':bit,'certain':certain})
        elif k == 'expect':
            events.append({'branch':name,'id':op['id'],'kind':k,'value':reg.expectation(op['pauli'])})
        elif k == 'inspect':
            events.append({'branch':name,'id':op['id'],'kind':k,'classical':dict(sorted(mem.items()))})
        else: raise ValueError(k)
    return events
