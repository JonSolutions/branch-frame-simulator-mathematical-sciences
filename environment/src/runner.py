"""Public command-line adapter for an execution engine."""
import json, sys
from engine import execute
if __name__ == '__main__':
    if len(sys.argv)!=3:
        raise SystemExit('usage: python /app/runner.py INPUT.json OUTPUT.json')
    with open(sys.argv[1],encoding='utf8') as f: program=json.load(f)
    with open(sys.argv[2],'w',encoding='utf8') as f:
        json.dump(execute(program),f,indent=2,sort_keys=True)
        f.write('\n')
