"""Sealed behavioral verifier. Candidate code never runs in this process."""
import json
import os
import pathlib
import random
import select
import subprocess
import sys
import time
import pytest
from trusted_model import execute as algebraic
from dense_oracle import execute as dense

ROOT=pathlib.Path(__file__).parent
CANDIDATE=os.environ.get('SUBMISSION_PATH','/app/engine.py')

# In the verifier image the candidate is executed as an unprivileged process,
# not imported into pytest. Sealed fixtures and the grading module are root-only.
WORKER='''import importlib.util,json,sys
path=sys.argv[1]
s=importlib.util.spec_from_file_location("candidate",path)
m=importlib.util.module_from_spec(s)
s.loader.exec_module(m)
for line in sys.stdin:
    case=json.loads(line)
    result=m.execute(case)
    print(json.dumps(result,separators=(",",":"),sort_keys=True,allow_nan=False),flush=True)
'''

class Candidate:
    def __init__(self):
        if not pathlib.Path(CANDIDATE).is_file():
            raise AssertionError('required absolute artifact missing: '+CANDIDATE)
        def drop_privileges():
            os.setgroups([])
            os.setgid(65534)
            os.setuid(65534)
        args={'stdin':subprocess.PIPE,'stdout':subprocess.PIPE,'stderr':subprocess.DEVNULL,
              'text':True,'bufsize':1,'cwd':'/app' if pathlib.Path('/app').exists() else str(ROOT.parent)}
        if os.geteuid()==0:args['preexec_fn']=drop_privileges
        self.proc=subprocess.Popen([sys.executable,'-I','-u','-c',WORKER,CANDIDATE],**args)
    def run(self,case,timeout=35):
        if self.proc.poll() is not None:
            raise AssertionError('candidate process terminated before response')
        try:
            self.proc.stdin.write(json.dumps(case,separators=(',',':'))+'\n')
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise AssertionError('candidate process crashed') from exc
        ready,_,_=select.select([self.proc.stdout],[],[],timeout)
        if not ready:
            self.proc.kill()
            raise AssertionError('candidate computation exceeded per-case limit')
        line=self.proc.stdout.readline()
        if not line:raise AssertionError('candidate exited without JSON response')
        try:return json.loads(line)
        except json.JSONDecodeError as exc:
            raise AssertionError('candidate emitted invalid JSON') from exc
    def close(self):
        if self.proc.poll() is None:self.proc.kill()
        self.proc.wait(timeout=3)

@pytest.fixture(scope='session')
def candidate():
    p=Candidate()
    yield p
    p.close()

def compare(candidate,case,expected):
    got=candidate.run(case)
    # Canonical JSON comparison avoids Python's bool == int coercion.
    actual=json.dumps(got,sort_keys=True,separators=(',',':'),allow_nan=False)
    target=json.dumps(expected,sort_keys=True,separators=(',',':'),allow_nan=False)
    assert actual==target, 'wrong ordered quantum/classical event transcript'

@pytest.mark.parametrize('file', ['small.jsonl','medium.jsonl','large.jsonl','stress.jsonl','dephase-small.jsonl','dephase-medium.jsonl','dephase-large.jsonl'])
def test_seeded_private_corpus(candidate,file):
    path=ROOT/'corpus'/file
    assert path.stat().st_size>100000
    with path.open() as f:
        for line_number,line in enumerate(f,1):
            case=json.loads(line)
            expected=algebraic(case)
            if case['n']<=6:
                other=dense(case)
                assert expected==other,'independent oracles disagree in '+file
            compare(candidate,case,expected)

def mini(seed):
    rng=random.Random(seed^0x91377)
    n=rng.randrange(1,7)
    ops=[];known=[];saved=[];branches=['root'];dephases=0
    def word():
        a=['I']*n
        for j in range(n):
            if rng.randrange(3)==0:a[j]=rng.choice('XYZ')
        if set(a)=={'I'}:a[rng.randrange(n)]=rng.choice('XYZ')
        return ''.join(a)
    def gate():
        g=rng.choice(['h','s','sdg','x','z','cx','cz','swap'] if n>1 else ['h','s','sdg','x','z'])
        if g in ('cx','cz','swap'):
            a,b=rng.sample(range(n),2)
            return {'name':g,**({'a':a,'b':b} if g=='swap' else {'c':a,'t':b})}
        return {'name':g,'q':rng.randrange(n)}
    for i in range(14+rng.randrange(33)):
        b=rng.choice(branches)
        r=rng.randrange(14)
        if r==0 and len(branches)<3:
            new='b'+str(len(branches));ops.append({'kind':'fork','from':b,'to':new})
            branches.append(new);known.append((new,next((v[:] for k,v in known if k==b),[])));continue
        slots=next((v for k,v in known if k==b),[])
        if r==1:
            tag='s'+str(i);ops.append({'kind':'save','branch':b,'tag':tag})
            saved.append((b,tag,slots[:]))
        elif r==2 and any(x[0]==b for x in saved):
            _,tag,hist=rng.choice([x for x in saved if x[0]==b])
            ops.append({'kind':'load','branch':b,'tag':tag})
            known=[(k, hist[:] if k==b else v) for k,v in known]
        elif r==3 and slots:
            ops.append({'kind':'guard','branch':b,'slot':rng.choice(slots),'equals':rng.randrange(2),'gate':gate()})
        elif r<8:ops.append({'kind':'gate','branch':b,**gate()})
        elif r<11:
            slot=f'v{i}';ops.append({'kind':'measure','branch':b,'id':f'{seed}/{i}','slot':slot,'pauli':word(),'coin':rng.randrange(2)})
            if not any(k==b for k,v in known):known.append((b,[]))
            next(v for k,v in known if k==b).append(slot)
        elif r==11:ops.append({'kind':'reset','branch':b,'id':f'{seed}/{i}','q':rng.randrange(n),'coin':rng.randrange(2)})
        elif r==12:ops.append({'kind':'expect','branch':b,'id':f'{seed}/{i}','pauli':word()})
        else:
            if rng.randrange(3)==0 and dephases<2:
                ops.append({'kind':'dephase','branch':b,'pauli':word()});dephases+=1
            else:ops.append({'kind':'inspect','branch':b,'id':f'{seed}/{i}'})
    return {'n':n,'ops':ops}

@pytest.mark.parametrize('batch',range(10))
def test_independent_differential_and_candidate(candidate,batch):
    # One thousand differently generated traces, each verified in two
    # mathematical representations; these do not depend on reference output.
    for i in range(batch*100,(batch+1)*100):
        case=mini(i+0x7500)
        expected=algebraic(case)
        truth=dense(case)
        assert expected==truth,'independent oracle mismatch on seed '+str(i)
        compare(candidate,case,truth)
