"""Local-only offline fallback when the pinned CTRF plugin is unavailable."""
import xml.etree.ElementTree as ET,json,pathlib,sys,time
src=pathlib.Path('/logs/verifier/junit.xml')
items=[]
try:
 root=ET.parse(src).getroot()
 for case in root.iter('testcase'):
  status='failed' if case.find('failure') is not None or case.find('error') is not None else 'skipped' if case.find('skipped') is not None else 'passed'
  items.append({'name':case.attrib.get('name','unknown'),'status':status,'duration':int(float(case.attrib.get('time','0'))*1000)})
except (ET.ParseError,FileNotFoundError,ValueError):pass
now=int(time.time()*1000)
pathlib.Path('/logs/verifier/ctrf.json').write_text(json.dumps({'results':{'tool':{'name':'pytest'},'summary':{
 'tests':len(items),'passed':sum(x['status']=='passed' for x in items),
 'failed':sum(x['status']=='failed' for x in items),'pending':0,
 'skipped':sum(x['status']=='skipped' for x in items),'other':0,
 'start':now,'stop':now},'tests':items}}))
