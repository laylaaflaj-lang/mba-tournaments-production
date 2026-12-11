#!/usr/bin/env python3
"""Publish only the exact reviewed MBA V11.35 Rules. No tournament/data writes."""
import datetime, hashlib, json, os, pathlib, subprocess, sys, urllib.request, urllib.error
os.umask(0o077)
HOST='https://mba-tournaments-production-default-rtdb.asia-southeast1.firebasedatabase.app/.settings/rules.json'
OLD='9da42a8f6ba415a287ab949deaecac9f8f8661b8bc48eb325eb34e4f09f15468'
NEW='3526666e0960b58dab17da6474a2fff9934337564c976ea3e7abefba8c620b8c'
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def main():
    require(sys.argv[1:]==['PUBLISH'],'Explicit PUBLISH argument required')
    reports=[]
    for p in pathlib.Path.home().glob('MBA_V1135_Rules_*/MBA_V1135_RULES_REVIEW.json'):
        try:
            x=json.loads(p.read_text())
            if x.get('project')=='mba-tournaments-production' and digest(x['original'])==OLD and digest(x['candidate'])==NEW:reports.append((p,x))
        except (OSError,ValueError,KeyError):pass
    require(bool(reports),'Exact reviewed report not found. No changes made.')
    path,doc=reports[-1]
    token=subprocess.check_output(['gcloud','auth','print-access-token'],text=True).strip()
    require(bool(token),'Google Cloud authentication unavailable')
    def call(method='GET',body=None):
        headers={'Authorization':'Bearer '+token,'Content-Type':'application/json','Cache-Control':'no-store'}
        req=urllib.request.Request(HOST,headers=headers,method=method,data=None if body is None else json.dumps(body,ensure_ascii=False).encode())
        with urllib.request.urlopen(req,timeout=60) as response:return json.load(response)
    live=call()
    if digest(live)==NEW:
        print('PASS: MBA V11.35 Rules already published and read-back verified.')
        return
    require(digest(live)==OLD,'Live Rules changed after review. STOP: no changes made.')
    folder=pathlib.Path.home()/('MBA_V1135_PrePublish_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S_%f'))
    folder.mkdir(mode=0o700)
    backup=folder/'original.json';backup.write_text(json.dumps(live,ensure_ascii=False,indent=2)+'\n')
    print('PASS: Live Rules match reviewed original. Backup:',backup,flush=True)
    try:call('PUT',doc['candidate'])
    except Exception:
        print('Publish response unsuccessful; checking live Rules before any further action.',flush=True)
        current=call()
        if digest(current)==NEW:
            print('PASS: MBA V11.35 Rules published and read-back verified.');return
        if digest(current)==OLD:raise RuntimeError('Rules unchanged; publication unsuccessful.')
        raise RuntimeError('Unexpected live Rules state. Do not retry automatically.')
    current=call()
    require(digest(current)==NEW,'Read-back mismatch. Do not proceed with app deployment.')
    print('PASS: MBA V11.35 Rules published and read-back verified.')
    print('No tournament, score, finance, user or Sigma data was written.')
if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('STOP:',type(exc).__name__,str(exc).split('?')[0]);sys.exit(1)
