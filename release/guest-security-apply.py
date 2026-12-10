#!/usr/bin/env python3
"""Production-only guest release; no changes to existing tournament, finance or account data."""
import copy, datetime, hashlib, json, os, pathlib, re, subprocess, sys, urllib.error, urllib.parse, urllib.request, uuid
os.umask(0o077)
HOST='https://mba-tournaments-production-default-rtdb.asia-southeast1.firebasedatabase.app'
SOURCE='https://raw.githubusercontent.com/laylaaflaj-lang/mba-tournaments-production/d88c4070afb2101036256b7a044ecb2148b67b5c/index.html'
REVIEW_HASH='c73503353e5d819609a7a34c76656c2f44b95a0ed0c927052541c7609d548e31'
HOME=pathlib.Path.home()/'mba-production-release-backups'
ANON="auth != null && auth.token.firebase.sign_in_provider === 'anonymous'"
REGISTERED="auth != null && auth.token.firebase.sign_in_provider !== 'anonymous'"
SUPER=REGISTERED+" && ((root.child('admins').child(auth.uid).child('active').val() === true && root.child('admins').child(auth.uid).child('role').val() === 'super') || (root.child('v3/access').child(auth.uid).child('active').val() === true && root.child('v3/access').child(auth.uid).child('role').val() === 'super'))"
NORMAL="root.child('v3/appControl/mode').val() === 'normal' && root.child('v3/appControl/viewerFeatures/live').val() !== false"
NOT_BLOCKED="!(root.child('v3/access').child(auth.uid).child('mbaStatus').val() === 'revoked' || root.child('v3/access').child(auth.uid).child('mbaStatus').val() === 'dismissed' || root.child('v3/access').child(auth.uid).child('mbaStatus').val() === 'held')"
GUEST=ANON+" && "+NORMAL+" && "+NOT_BLOCKED
PUBLIC="root.child('v3/publicTournaments').child($tid).child('visible').val() === true"
MATCH="root.child('v3/guestLiveIndex').child($tid).child('matches').child($matchId).exists()"
LIVE="root.child('v3/tournaments').child($tid).child('results').child($matchId).child('mode').val() === 'live'"
TIME="newData.isNumber() && newData.val() >= now - 15000 && newData.val() <= now + 15000"
OWN=ANON+" && auth.uid === $uid"
def require(ok,msg):
    if not ok: raise RuntimeError(msg)
def obj(v): return v if isinstance(v,dict) else {}
def vals(v): return list(v.values()) if isinstance(v,dict) else [x for x in v if x is not None] if isinstance(v,list) else []
def digest(v): return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def save(path,v): path.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8')
def token(): return subprocess.check_output(['gcloud','auth','print-access-token'],text=True).strip()
def http(url,bearer=None,method='GET',data=None,etag=None,read_etag=False):
    h={'Content-Type':'application/json'}
    if bearer: h['Authorization']='Bearer '+bearer
    if etag: h['If-Match']=etag
    if read_etag: h['X-Firebase-ETag']='true'
    body=None if method=='GET' else json.dumps(data,ensure_ascii=False).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url,data=body,headers=h,method=method),timeout=180) as r:
            raw=r.read()
            return r.status,json.loads(raw) if raw else None,r.headers.get('ETag')
    except urllib.error.HTTPError as e:
        try: v=json.loads(e.read())
        except Exception: v={}
        return e.code,v,None
def admin(tok,path,method='GET',data=None,etag=None,read_etag=False):
    s,v,e=http(HOST+path,tok,method,data,etag,read_etag)
    require(200<=s<300,'Production request failed: '+path+' HTTP '+str(s))
    return v,e
def build_rules(before):
    require(digest(before)==REVIEW_HASH,'Rules no longer match the reviewed file; STOP')
    after=copy.deepcopy(before)
    rules=after['rules']; v3=rules['v3']
    require(rules.get('.read') is False and rules.get('.write') is False,'Root permissions not closed')
    require(v3.get('.read') in (None,False) and v3.get('.write') in (None,False),'Broad v3 permission')
    require('guestPresence' not in v3 and 'guestLiveIndex' not in v3,'Guest rules already exist')
    def guard(n):
        for k,x in list(n.items()):
            if k in ('.read','.write') and isinstance(x,str):
                n[k]='('+x+') && ('+REGISTERED+')'
            elif isinstance(x,dict):guard(x)
    guard(rules)
    # Existing grants for non-anonymous accounts retain their prior predicates.
    p=v3['publicTournaments']; p['.read']='('+p['.read']+') || ('+GUEST+')'
    p['$tid']['$other']={'.validate':False}
    for field in ('name','date','visible'):
        p['$tid'].setdefault(field,{'.validate':True})
    result=v3['tournaments']['$tid']['results']['$matchId']
    for k in ('a','b','mode'):
        item=result.setdefault(k,{})
        require('.read' not in item,'Unexpected existing score-field read rule')
        item['.read']=GUEST+' && '+PUBLIC+' && '+MATCH+(' && '+LIVE if k in ('a','b') else '')
    valid_text=lambda n:'newData.isString() && newData.val().length > 0 && newData.val().length <= '+str(n)
    valid_num='newData.isNumber() && newData.val() >= 0 && newData.val() <= 10000 && newData.val() % 1 === 0'
    v3['guestLiveIndex']={
        '.read':SUPER,
        '$tid':{
            '.read':GUEST+' && '+PUBLIC,
            '.write':SUPER+' && ('+PUBLIC+' || !newData.exists())',
            '.validate':"newData.hasChildren(['version'])",
            'version':{'.validate':'newData.val() === 1'},
            'matches':{'$mid':{'.validate':"newData.hasChildren(['category','sideA','sideB','court','slot'])",
                'category':{'.validate':valid_text(120)},'sideA':{'.validate':valid_text(240)},'sideB':{'.validate':valid_text(240)},
                'court':{'.validate':valid_num},'slot':{'.validate':valid_num},'$other':{'.validate':False}}},
            '$other':{'.validate':False}}}
    v3['guestPresence']={'.read':SUPER,'$uid':{
        'lastSeen':{'.write':OWN+' && '+GUEST+' && newData.exists()','.validate':TIME},
        'sessions':{'$sid':{'.write':OWN+' && (!newData.exists() || ('+GUEST+'))','.validate':"$sid.matches(/^[A-Za-z0-9_-]{8,100}$/) && "+TIME}},
        '$other':{'.validate':False}}}
    return after
def safe_label(x,n):
    x=str(x or '').strip()
    require(bool(x) and len(x)<=n,'Missing/oversized public label; review fixture data')
    require(not re.search(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?:\d[ .()+-]*){10,}',x),'Possible private contact in public label; STOP')
    return x
def public_index(tok):
    pubs,_=admin(tok,'/v3/publicTournaments.json')
    cfg,_=admin(tok,'/v3/appControl.json')
    require(obj(cfg).get('mode')=='normal','App Control not in normal mode')
    require(obj(obj(cfg).get('viewerFeatures')).get('live') is not False,'Live Viewer feature disabled')
    require(isinstance(pubs,dict) and pubs,'No public tournaments')
    index={}
    for tid,p in pubs.items():
        require(isinstance(p,dict) and set(p)=={'name','date','visible'} and p['visible'] is True,'Unexpected public catalog data; STOP')
        safe_label(p['name'],200)
        require(isinstance(p['date'],str) and (not p['date'] or re.fullmatch(r'\d{4}-\d{2}-\d{2}',p['date'])),'Unexpected public date')
        t,_=admin(tok,'/v3/tournaments/'+tid+'.json')
        require(isinstance(t,dict),'Missing public tournament')
        teams={str(x.get('id')):x for x in vals(t.get('teams')) if isinstance(x,dict)}
        categories={str(x.get('id')):x for x in vals(t.get('categories')) if isinstance(x,dict)}
        matches={}
        for mid,m in obj(t.get('fixtures')).items():
            if not m.get('a') or not m.get('b'):continue
            c=categories.get(str(m.get('categoryId')))
            require(c is not None,'Fixture category missing')
            entrants={str(x.get('id')):x for x in vals(c.get('entrants')) if isinstance(x,dict)}
            def label(eid):
                e=entrants.get(str(eid))
                require(e is not None,'Fixture entry missing')
                team=teams.get(str(e.get('teamId')))
                require(team is not None,'Fixture team missing')
                names={str(x.get('id')):x.get('name') for x in vals(team.get('players')) if isinstance(x,dict)}
                ids=vals(e.get('playerIds'))
                text=' & '.join(safe_label(names.get(str(pid)),120) for pid in ids) if ids else safe_label(team.get('name'),120)
                return safe_label(text,240)
            def number(x):
                x=int(x or 0)
                require(0<=x<=10000,'Invalid court/slot')
                return x
            matches[mid]={'category':safe_label(c.get('name') or 'Match',120),'sideA':label(m['a']),'sideB':label(m['b']),'court':number(m.get('court')),'slot':number(m.get('slot'))}
        index[tid]={'version':1}
        if matches:index[tid]['matches']=matches
    return index
def prepare():
    tok=token()
    before,_=admin(tok,'/.settings/rules.json')
    after=build_rules(before)
    idx=public_index(tok)
    existing,etag=admin(tok,'/v3/guestLiveIndex.json',read_etag=True)
    require(existing is None and etag,'Guest index exists or ETag missing; STOP')
    folder=HOME/('guest-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S-%f'))
    folder.mkdir(parents=True,mode=0o700)
    save(folder/'rules-before.json',before);save(folder/'rules-after.json',after);save(folder/'guest-index.json',idx)
    print('PASS: Rules match reviewed version')
    print('PASS: Public catalog and score labels checked')
    print('Public tournaments:',len(idx),'Scheduled matches:',sum(len(x.get('matches',{})) for x in idx.values()))
    print('Private backup:',folder)
    print('No database or rules writes yet.')
    if '--apply' not in sys.argv:return
    print('Anonymous must still be OFF. Type APPLY to install only the guest rules and new schedule index:',flush=True)
    with open('/dev/tty') as tty:answer=tty.readline().strip()
    if answer!='APPLY':print('CANCELLED - NO WRITES');return
    require(admin(tok,'/.settings/rules.json')[0]==before,'Rules changed during review')
    require(public_index(tok)==idx,'Public schedule changed during review')
    require(admin(tok,'/v3/guestLiveIndex.json',read_etag=True)==(None,etag),'Guest index changed')
    admin(tok,'/v3/guestLiveIndex.json','PUT',idx,etag)
    require(admin(tok,'/v3/guestLiveIndex.json')[0]==idx,'Guest index verification failed')
    print('PASS: New score index installed')
    require(admin(tok,'/.settings/rules.json')[0]==before,'Rules changed; index remains inaccessible to normal users')
    admin(tok,'/.settings/rules.json','PUT',after)
    require(digest(admin(tok,'/.settings/rules.json')[0])==digest(after),'Rules read-back mismatch; review backup')
    print('SUCCESS: GUEST RULES AND INDEX VERIFIED')
    print('Existing tournament, finance, registered account, TEST and Sigma data untouched.')
    print('Keep Anonymous OFF until the matching guest app is published.')
if __name__=='__main__':
    try:prepare()
    except Exception as e:print('STOP:',type(e).__name__,str(e).split('?')[0]);sys.exit(1)
