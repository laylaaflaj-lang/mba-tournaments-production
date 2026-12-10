#!/usr/bin/env python3
"""Production guest preflight. No database/rules writes. Creates then deletes one temporary anonymous Auth account if enabled."""
import json, re, subprocess, urllib.request, urllib.parse, urllib.error, sys
PROJECT='mba-tournaments-production'
HOST='https://mba-tournaments-production-default-rtdb.asia-southeast1.firebasedatabase.app'
SOURCE='https://raw.githubusercontent.com/laylaaflaj-lang/mba-tournaments-production/d88c4070afb2101036256b7a044ecb2148b67b5c/index.html'
def call(url, token=None, data=None):
    headers={'Content-Type':'application/json'}
    if token: headers['Authorization']='Bearer '+token
    body=None if data is None else json.dumps(data).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=headers),timeout=120) as r:
            return r.status,json.load(r)
    except urllib.error.HTTPError as e:
        try: payload=json.loads(e.read())
        except Exception: payload={}
        return e.code,payload
def require(cond,msg):
    if not cond: raise RuntimeError(msg)
def main():
    token=subprocess.check_output(['gcloud','auth','print-access-token'],text=True).strip()
    status,root=call(HOST+'/.settings/rules.json',token)
    require(status==200,'Cannot read Production rules')
    rules=root.get('rules',{})
    require(rules.get('.read') is False and rules.get('.write') is False,'Root permissions not closed; review required')
    v3=rules.get('v3',{})
    require(v3.get('.read') in (None,False) and v3.get('.write') in (None,False),'Broad v3 permission; review required')
    print('PASS: Root and v3 broad permissions closed')
    print('Guest presence rule:', 'PRESENT' if 'guestPresence' in v3 else 'NOT INSTALLED')
    status,cfg=call('https://identitytoolkit.googleapis.com/admin/v2/projects/'+PROJECT+'/config',token)
    if status==200:
        enabled=cfg.get('signIn',{}).get('anonymous',{}).get('enabled',False)
        print('Anonymous provider:', 'ENABLED' if enabled else 'DISABLED')
        if not enabled:
            print('STOP: Enable Anonymous only after reviewing production rules.')
            return
    else:
        print('Anonymous provider settings unavailable via admin API; testing guest sign-in.')
    with urllib.request.urlopen(SOURCE,timeout=120) as r: html=r.read().decode()
    config=re.search(r'const firebaseConfig=\{[\s\S]*?\};',html)
    require(config and PROJECT in config.group(0),'Production app config mismatch')
    match=re.search(r"apiKey\s*:\s*['\"]([^'\"]+)['\"]",config.group(0))
    require(match,'API key not found')
    key=match.group(1)
    identity='https://identitytoolkit.googleapis.com/v1/accounts:'
    query='?key='+urllib.parse.quote(key)
    status,guest=call(identity+'signUp'+query,data={'returnSecureToken':True})
    if status!=200:
        code=str(guest.get('error',{}).get('message','UNKNOWN')).split(' : ')[0]
        print('Guest sign-in:',status,code[:100])
        print('STOP: No guest account created.')
        return
    guest_token=guest.get('idToken')
    require(guest_token,'Guest token unavailable')
    print('PASS: Anonymous sign-in works (temporary account)')
    def anon(path):
        return call(HOST+'/'+path+'.json?'+urllib.parse.urlencode({'auth':guest_token}))
    fail=0
    try:
        status,pubs=anon('v3/publicTournaments')
        print('Public tournament catalog:', 'PASS' if status==200 else 'FAIL',status)
        if status!=200:fail+=1
        ids=[k for k,v in (pubs or {}).items() if isinstance(v,dict) and v.get('visible') is not False] if isinstance(pubs,dict) and status==200 else []
        print('Public tournaments accessible:',len(ids))
        if not ids:fail+=1
        for tid in ids:
            status,event=anon('v3/tournaments/'+tid)
            if status!=200 or not isinstance(event,dict):
                fail+=1
                print('Public event read: FAIL',status)
                continue
            private={'email','emailid','phone','phonenumber','mobile','mobilenumber','password','token','paymentstatus','paidamount','paymentdetails','bankaccount','upiid'}
            def scan(x):
                if isinstance(x,dict):return sum((re.sub(r'[^a-z0-9]','',k.lower()) in private)+scan(v) for k,v in x.items())
                if isinstance(x,list):return sum(scan(v) for v in x)
                return 0
            n=scan(event)
            print('Public event read: PASS | sensitive-field name matches:',n)
            if n:fail+=1
        paths=['','v3','v3/finance','v3/privateRegistrations','v3/access','v3/tournamentAccess','v3/userActivity','v3/playerLibrary','v3/guestPresence']
        for tid in ids:paths.extend(['v3/finance/'+tid,'v3/privateRegistrations/'+tid])
        for path in paths:
            status,_=anon(path)
            good=status in (401,403)
            print('Private read',path.split('/')[1] if path.startswith('v3/') else path or 'root',':','DENIED (PASS)' if good else 'UNEXPECTED',status)
            if not good:fail+=1
        print('READ PREFLIGHT:', 'PASS' if fail==0 else 'STOP - '+str(fail)+' check(s) need review')
        print('Write permissions and browser rendering still require runtime/emulator testing.')
    finally:
        status,_=call(identity+'delete'+query,data={'idToken':guest_token})
        print('Temporary anonymous account cleanup:', 'PASS' if status==200 else 'CHECK REQUIRED')
    print('No Firebase database or rules writes.')
if __name__=='__main__':
    try:main()
    except Exception as exc:print('STOP:',type(exc).__name__,str(exc).split('?')[0]);sys.exit(1)
