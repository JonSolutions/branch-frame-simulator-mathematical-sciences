"""Ensure a valid binary-grade CTRF result even after import/crash failures."""
import json,pathlib,sys,time
report=pathlib.Path('/logs/verifier/ctrf.json')
try:
    current=json.loads(report.read_text())
    result=current['results'];summary=result['summary']
    assert isinstance(result['tests'],list)
    assert isinstance(summary['tests'],int)
    assert summary['tests']>=0
except (OSError,KeyError,ValueError,TypeError,AssertionError):
    now=int(time.time()*1000)
    report.write_text(json.dumps({'results':{'tool':{'name':'pytest'},
      'summary':{'tests':1,'passed':0,'failed':1,'pending':0,'skipped':0,'other':0,'start':now,'stop':now},
      'tests':[{'name':'verifier exited before producing CTRF','status':'failed','duration':0}]}}))
