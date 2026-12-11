#!/usr/bin/env python3
"""MBA-only V11.36 gallery migration. Exact V11.35 baseline; no data writes."""
import copy, datetime, hashlib, json, os, pathlib, subprocess, sys, urllib.request
os.umask(0o077)
HOST='https://mba-tournaments-production-default-rtdb.asia-southeast1.firebasedatabase.app/.settings/rules.json'
OLD='3526666e0960b58dab17da6474a2fff9934337564c976ea3e7abefba8c620b8c'
NEW='08d3ad8ed478d977a311681899b7122b584935547df980f6fb886af20dfe6cc2'
REG="auth != null && auth.token.firebase.sign_in_provider !== 'anonymous'"
ANON="auth != null && auth.token.firebase.sign_in_provider === 'anonymous'"
GUARD="!(root.child('v3/access').child(auth.uid).child('mbaStatus').val() === 'revoked' || root.child('v3/access').child(auth.uid).child('mbaStatus').val() === 'dismissed' || root.child('v3/access').child(auth.uid).child('mbaStatus').val() === 'held')"
ACL="root.child('v3/galleryPermissions').child($tid).child($posterId)"
CAT="root.child('v3/galleryCatalog').child($tid).child($posterId).exists()"
PUB="root.child('v3/guestV1130/catalog').child($tid).exists()"
GIDX="root.child('v3/guestGalleryV1136').child($tid).child($posterId).val() === true"
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def change(s,old,new):
    require(s.count(old)==1,'Unexpected existing rule shape')
    return s.replace(old,new)
def candidate(before):
    require(digest(before)==OLD,'Live Rules differ from reviewed V11.35 baseline')
    doc=copy.deepcopy(before);r=doc['rules'];v=r['v3'];old=before['rules']['v3']
    require(r.get('.read') is False and r.get('.write') is False and v.get('.read') in (None,False) and v.get('.write') in (None,False),'Broad root access not permitted')
    require('guestGalleryV1136' not in v,'Guest gallery already exists')
    sup=v['guestV1130']['.write']
    t_scope=v['tournaments']['$tid']['.read']
    reg_scope='('+REG+' && ('+t_scope+') && '+GUARD+')'
    guest_scope='('+ANON+' && root.child(\'v3/appControl/mode\').val() === \'normal\' && '+GUARD+' && '+PUB+')'
    public_aud=ACL+".child('audience').val() === 'public'"
    selected_aud="("+ACL+".child('audience').val() === 'selected' && "+ACL+".child('allowedUids').child(auth.uid).val() === true)"
    acl=v['galleryPermissions']['$tid']['$posterId'];acl['.validate']=change(acl['.validate'],"newData.child('audience').val() === 'all'","(newData.child('audience').val() === 'all' || newData.child('audience').val() === 'public')")
    cat=v['galleryCatalog']['$tid'];cat['.read']='('+cat['.read']+') || '+reg_scope
    post=v['posters']['$tid']['$posterId'];post['.validate']=change(post['.validate'],"newData.child('imageData').val().length <= 140000","newData.child('imageData').val().length <= 1600000 && newData.child('imageData').val().matches(/^data:image\\/jpeg;base64,[A-Za-z0-9+\\/=]+$/)")
    post['.read']='('+post['.read']+') || ('+reg_scope+' && '+CAT+' && ('+ACL+".child('audience').val() === 'all' || "+public_aud+' || '+selected_aud+'))'
    guest_photo='('+guest_scope+' && '+CAT+' && '+GIDX+' && '+public_aud+')'
    for field in ('title','imageData','createdAt'):
        require(field not in post,'Unexpected existing field rule');post[field]={'.read':guest_photo}
    v['guestGalleryV1136']={'$tid':{'.read':'('+sup+') || '+guest_scope,'.write':sup,'$posterId':{'.validate':'newData.val() === true'}}}
    require(set(v)-set(old)=={'guestGalleryV1136'} and all(v[k]==old[k] for k in old if k not in ('posters','galleryCatalog','galleryPermissions')),'Unexpected changed rule path')
    require(all(r[k]==before['rules'][k] for k in r if k!='v3'),'Unexpected changed root rule')
    require(digest(doc)==NEW,'Candidate hash differs; do not publish')
    return doc
def main():
    if len(sys.argv)==3 and sys.argv[1]=='--check-file':
        d=json.loads(pathlib.Path(sys.argv[2]).read_text());before=d.get('candidate',d);candidate(before);print('PASS: exact baseline; gallery-only diff');return
    require(sys.argv[1:]==['PUBLISH'],'Explicit PUBLISH argument required')
    token=subprocess.check_output(['gcloud','auth','print-access-token'],text=True).strip();require(bool(token),'Cloud authentication unavailable')
    def call(method='GET',body=None):
        req=urllib.request.Request(HOST,method=method,headers={'Authorization':'Bearer '+token,'Content-Type':'application/json','Cache-Control':'no-store'},data=None if body is None else json.dumps(body,ensure_ascii=False).encode())
        with urllib.request.urlopen(req,timeout=60) as response:return json.load(response)
    before=call()
    if digest(before)==NEW:print('PASS: V11.36 gallery Rules already published and verified');return
    after=candidate(before)
    folder=pathlib.Path.home()/('MBA_V1136_PrePublish_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S_%f'));folder.mkdir(mode=0o700)
    (folder/'original.json').write_text(json.dumps(before,ensure_ascii=False,indent=2)+'\n');(folder/'candidate.json').write_text(json.dumps(after,ensure_ascii=False,indent=2)+'\n')
    require(digest(call())==OLD,'Rules changed since review; no publish')
    try:call('PUT',after)
    except Exception:
        current=call();require(digest(current)==NEW,'Publish failed or unexpected state; inspect live Rules')
    require(digest(call())==NEW,'Read-back mismatch; do not deploy app')
    print('PASS: MBA V11.36 gallery Rules published and verified. Backup:',folder)
    print('No tournament, scores, finance, user, existing image, or Sigma data was written.')
if __name__=='__main__':
    try:main()
    except Exception as e:print('STOP:',type(e).__name__,str(e).split('?')[0]);sys.exit(1)
