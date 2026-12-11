#!/usr/bin/env python3
"""MBA-only V11.36: read-only candidate generation from exact reviewed baseline."""
import copy, datetime, hashlib, json, os, pathlib, subprocess, sys, urllib.request
os.umask(0o077)
HOST='https://mba-tournaments-production-default-rtdb.asia-southeast1.firebasedatabase.app/.settings/rules.json'
OLD='3526666e0960b58dab17da6474a2fff9934337564c976ea3e7abefba8c620b8c'
NEW='7e386f3706998e8c0dfb6ce19153638d544485f044f7ed650a374378cbac0f2a'
REG="auth != null && auth.token.firebase.sign_in_provider !== 'anonymous'"
ANON="auth != null && auth.token.firebase.sign_in_provider === 'anonymous'"
GUARD="!(root.child('v3/access').child(auth.uid).child('mbaStatus').val() === 'revoked' || root.child('v3/access').child(auth.uid).child('mbaStatus').val() === 'dismissed' || root.child('v3/access').child(auth.uid).child('mbaStatus').val() === 'held')"
ACL="root.child('v3/galleryPermissions').child($tid).child($posterId)"
CAT="root.child('v3/galleryCatalog').child($tid).child($posterId).exists()"
PUB="root.child('v3/guestV1130/catalog').child($tid).exists()"
POST="root.child('v3/posters').child($tid).child($posterId)"
GIDX="root.child('v3/guestGalleryV1136').child($tid).child($posterId).exists()"
HD="root.child('v3/gallerySettingsV1136').child($tid).child('hdEnabled').val() !== false"
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def change(s,old,new):
    require(s.count(old)==1,'Unexpected existing rule shape');return s.replace(old,new)
def candidate(before):
    require(digest(before)==OLD,'Live Rules differ from reviewed V11.35 baseline')
    doc=copy.deepcopy(before);r=doc['rules'];v=r['v3'];old=before['rules']['v3']
    require(r.get('.read') is False and r.get('.write') is False and v.get('.read') in (None,False) and v.get('.write') in (None,False),'Broad root access not permitted')
    additions={'guestGalleryV1136','galleryHdV1136','gallerySettingsV1136'}
    require(not additions.intersection(v),'V11.36 Rules already exist')
    sup=v['guestV1130']['.write'];t_scope=v['tournaments']['$tid']['.read']
    reg_scope='('+REG+' && ('+t_scope+') && '+GUARD+')'
    guest_scope='('+ANON+" && root.child('v3/appControl/mode').val() === 'normal' && "+GUARD+' && '+PUB+')'
    public_aud=ACL+".child('audience').val() === 'public'"
    selected_aud="("+ACL+".child('audience').val() === 'selected' && "+ACL+".child('allowedUids').child(auth.uid).val() === true)"
    acl=v['galleryPermissions']['$tid']['$posterId'];acl['.validate']=change(acl['.validate'],"newData.child('audience').val() === 'all'","(newData.child('audience').val() === 'all' || newData.child('audience').val() === 'public')")
    cat=v['galleryCatalog']['$tid'];cat['.read']='('+cat['.read']+') || '+reg_scope
    post=v['posters']['$tid']['$posterId'];creator="newData.child('createdBy').val() === auth.uid"
    post['.validate']=change(post['.validate'],creator,'('+creator+" || (("+sup+") && data.exists() && newData.child('createdBy').val() === data.child('createdBy').val()))")
    post['.read']='('+post['.read']+') || ('+reg_scope+' && '+CAT+' && ('+ACL+".child('audience').val() === 'all' || "+public_aud+' || '+selected_aud+'))'
    guest_photo='('+guest_scope+' && '+CAT+' && '+GIDX+' && '+public_aud+' && '+POST+'.exists())'
    for field in ('title','imageData','createdAt','hdAvailable'):
        require(field not in post,'Unexpected existing field rule');post[field]={'.read':guest_photo}
    post['hdAvailable']['.validate']='newData.isBoolean() && (('+sup+') || newData.val() === false || newData.val() === data.val())'
    v['guestGalleryV1136']={'$tid':{'.read':'('+sup+') || '+guest_scope,'.write':sup,'$posterId':{'.validate':'newData.isNumber() && newData.val() > 0'}}}
    hd_read='('+HD+') && '+POST+'.exists() && '+POST+".child('hdAvailable').val() === true && (("+post['.read']+') || '+guest_photo+')'
    v['galleryHdV1136']={'$tid':{'$posterId':{'.read':hd_read,'.write':'('+sup+') && (!newData.exists() || ('+HD+'))','.validate':r"newData.isString() && newData.val().length <= 666600 && newData.val().matches(/^data:image\/jpeg;base64,[A-Za-z0-9+\/=]+$/)"}}}
    v['gallerySettingsV1136']={'$tid':{'.read':sup,'.write':sup,'.validate':"newData.hasChildren(['hdEnabled'])",'hdEnabled':{'.validate':'newData.isBoolean()'},'$other':{'.validate':False}}}
    require(v['guestV1130']==old['guestV1130'],'Existing Guest rules changed')
    require(set(v)-set(old)==additions and all(v[k]==old[k] for k in old if k not in ('posters','galleryCatalog','galleryPermissions')),'Unexpected changed rule path')
    require(all(r[k]==before['rules'][k] for k in r if k!='v3'),'Unexpected changed root rule')
    require(digest(doc)==NEW,'Candidate differs from offline-reviewed rules')
    return doc
def main():
    require(len(sys.argv)==1,'Read-only review takes no arguments')
    token=subprocess.check_output(['gcloud','auth','print-access-token'],text=True).strip();require(bool(token),'Cloud authentication unavailable')
    req=urllib.request.Request(HOST,headers={'Authorization':'Bearer '+token,'Cache-Control':'no-store'})
    with urllib.request.urlopen(req,timeout=60) as response:before=json.load(response)
    after=candidate(before)
    folder=pathlib.Path.home()/('MBA_V1136_Rules_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S_%f'));folder.mkdir(mode=0o700)
    report=folder/'MBA_V1136_RULES_REVIEW.json';report.write_text(json.dumps({'project':'mba-tournaments-production','read_only':True,'original':before,'candidate':after},ensure_ascii=False,indent=2)+'\n')
    print('PASS: exact baseline and reviewed gallery-only candidate. No production writes.');print('Candidate SHA256:',digest(after));print(report)
if __name__=='__main__':
    try:main()
    except Exception as e:print('STOP:',type(e).__name__,str(e).split('?')[0]);sys.exit(1)
