#!/usr/bin/env python3
"""MBA V11.35: read-only live Rules audit and narrow candidate merge.
No database writes, no Rules publishing, no auth creation.
Run from signed-in Google Cloud Shell. Keep the report private.
"""
import copy, datetime, json, os, pathlib, subprocess, sys, urllib.request
os.umask(0o077)
PROJECT = 'mba-tournaments-production'
HOST = 'https://mba-tournaments-production-default-rtdb.asia-southeast1.firebasedatabase.app'
REGISTERED = "auth != null && auth.token.firebase.sign_in_provider !== 'anonymous'"
SUPER = "("+REGISTERED+" && ((root.child('admins').child(auth.uid).child('active').val() === true && root.child('admins').child(auth.uid).child('role').val() === 'super') || (root.child('v3').child('access').child(auth.uid).child('active').val() === true && root.child('v3').child('access').child(auth.uid).child('role').val() === 'super')))"
APPEARANCE = r"newData.isString() && newData.val().length <= 100 && newData.val().matches(/^(modern|classic|mono|malayalam)\|(normal|medium|large|extra)\|(bold|normal)\|(italic|normal)\|(underline|none)\|(white|yellow|red|green|blue|dark)\|(navy|green|red|black|purple|light)\|(left|center|right)$/)"
def require(ok, reason):
    if not ok: raise RuntimeError(reason)
def candidate(original):
    require(isinstance(original.get('rules'),dict),'Not a complete Firebase Rules file')
    doc=copy.deepcopy(original)
    root=doc['rules']; v=root['v3']
    require(root.get('.read') is False and root.get('.write') is False,'Root must be default deny')
    require(v.get('.read') in (False,None) and v.get('.write') in (False,None),'Unexpected v3 access')
    require(all(k in v for k in ['announcements','noticeVisibility','guestV1130','tournaments','access','finance','tournamentAccess','publicTournaments','privateRegistrations','appControl','quickVisibilityV1130']),'Live V11.34 Rules incomplete or unexpected')
    require('venueDisplayV1135' not in v and 'venueSettingsV1135' not in v,'Venue rules already exist; manual review')
    ann=v['announcements']['$noticeId']
    old_write=ann.get('.write',''); old_val=ann.get('.validate','')
    require(isinstance(old_write,str) and all(s in old_write for s in ['!data.exists()','!newData.exists()','createdBy','settingsWrite']),'Notice write rule differs from reviewed create/delete policy')
    creator="newData.child('createdBy').val() === auth.uid"
    require(isinstance(old_val,str) and old_val.count(creator)==1 and "newData.hasChildren(['title','body','important','createdAt','expiresAt','createdBy'])" in old_val,'Notice validation differs from reviewed policy')
    require('appearance' not in ann,'Appearance rule already exists; review')
    same="data.exists() && newData.exists() && newData.child('createdBy').val() === data.child('createdBy').val() && newData.child('createdAt').val() === data.child('createdAt').val()"
    edit=SUPER+" && "+same
    ann['.write']="("+old_write+") || ("+edit+")"
    ann['.validate']=old_val.replace(creator,"(("+creator+") || ("+edit+"))")
    ann['appearance']={'.validate':APPEARANCE}
    guest=v['guestV1130']
    notice=guest['content']['$tid']['notices']['$id']
    require(notice.get('$other',{}).get('.validate') is False and all(k in notice for k in ['title','body','createdAt','expiresAt']) and 'appearance' not in notice,'Guest notice schema differs from expected')
    notice['appearance']={'.validate':APPEARANCE}
    # Preserve the actual deployed tournament read scope; anonymous users must
    # instead be eligible for the selected Guest catalog entry.
    registered_scope=v['tournaments']['$tid'].get('.read')
    catalog_scope=guest['catalog'].get('.read')
    require(isinstance(registered_scope,str) and 'auth' in registered_scope and '$tid' in registered_scope,'Tournament read policy needs review')
    require(isinstance(catalog_scope,str) and 'anonymous' in catalog_scope and '$tid' not in catalog_scope,'Guest catalog policy needs review')
    status_guard="!(root.child('v3/access').child(auth.uid).child('mbaStatus').val() === 'revoked' || root.child('v3/access').child(auth.uid).child('mbaStatus').val() === 'dismissed' || root.child('v3/access').child(auth.uid).child('mbaStatus').val() === 'held')"
    guest_scope="auth != null && auth.token.firebase.sign_in_provider === 'anonymous' && ("+catalog_scope+") && root.child('v3/guestV1130/catalog').child($tid).exists()"
    reg_scope=REGISTERED+" && ("+registered_scope+") && "+status_guard
    url_rule=r"newData.isString() && newData.val().length <= 600 && newData.val().matches(/^https:\/\/[^ ]+$/)"
    def venue(read, public):
        return {'$tid':{'.read':read,'.write':SUPER,
            '.validate':"newData.hasChildren(['url','shown'])",
            'url':{'.validate':url_rule},
            'shown':{'.validate':'newData.val() === true' if public else 'newData.isBoolean()'},
            '$other':{'.validate':False}}}
    v['venueSettingsV1135']=venue(SUPER,False)
    v['venueDisplayV1135']=venue("("+SUPER+") || ("+reg_scope+") || ("+guest_scope+")",True)
    old=original['rules']['v3']
    require(set(v)-set(old)=={'venueSettingsV1135','venueDisplayV1135'},'Unexpected rule additions')
    require(all(v[k]==old[k] for k in old if k not in ('announcements','guestV1130')),'Unexpected existing path changed')
    require(all(root[k]==original['rules'][k] for k in root if k!='v3'),'Unexpected root rule changed')
    return doc
def main():
    if len(sys.argv)==3 and sys.argv[1]=='--from-file':
        original=json.loads(pathlib.Path(sys.argv[2]).read_text())
    else:
        token=subprocess.check_output(['gcloud','auth','print-access-token'],text=True).strip()
        require(bool(token),'Cloud Shell login missing')
        request=urllib.request.Request(HOST+'/.settings/rules.json',headers={'Authorization':'Bearer '+token,'Cache-Control':'no-store'})
        with urllib.request.urlopen(request,timeout=60) as response: original=json.load(response)
    after=candidate(original)
    folder=pathlib.Path.home()/('MBA_V1135_Rules_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S_%f'))
    folder.mkdir(mode=0o700)
    report=folder/'MBA_V1135_RULES_REVIEW.json'
    report.write_text(json.dumps({'project':PROJECT,'read_only':True,'original':original,'candidate':after},indent=2,ensure_ascii=False)+'\n')
    (folder/'original.json').write_text(json.dumps(original,indent=2,ensure_ascii=False)+'\n')
    (folder/'candidate.json').write_text(json.dumps(after,indent=2,ensure_ascii=False)+'\n')
    print('PASS: Narrow Rules candidate prepared. No production writes.')
    print('Download only this review file and return it privately:')
    print(report)
if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('STOP: '+type(exc).__name__+': '+str(exc).split('?')[0])
        sys.exit(1)
