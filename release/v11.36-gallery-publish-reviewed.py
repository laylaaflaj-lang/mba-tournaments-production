#!/usr/bin/env python3
"""Publish only the exact MBA V11.36 reviewed gallery rules; never write tournament data."""
import datetime, importlib.util, json, os, pathlib, subprocess, sys, urllib.request
os.umask(0o077)
spec=importlib.util.spec_from_file_location("prepare", pathlib.Path(__file__).with_name("mba_v1136.py"))
p=importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
def main():
    p.require(sys.argv[1:]==["PUBLISH"],"Explicit PUBLISH required")
    token=subprocess.check_output(["gcloud","auth","print-access-token"],text=True).strip()
    p.require(bool(token),"Cloud authentication unavailable")
    def call(method="GET",body=None):
        req=urllib.request.Request(p.HOST,method=method,headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","Cache-Control":"no-store"},data=None if body is None else json.dumps(body,ensure_ascii=False).encode())
        with urllib.request.urlopen(req,timeout=60) as response:return json.load(response)
    before=call()
    if p.digest(before)==p.NEW:
        print("PASS: exact V11.36 Gallery Rules already live; no writes.");return
    after=p.candidate(before)
    folder=pathlib.Path.home()/("MBA_V1136_PrePublish_"+datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S_%f"))
    folder.mkdir(mode=0o700)
    for name,doc in [("original.json",before),("candidate.json",after)]:
        (folder/name).write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n")
    p.require(p.digest(call())==p.OLD,"Live rules changed; no publish")
    try:call("PUT",after)
    except Exception:
        p.require(p.digest(call())==p.NEW,"Publish failed or state uncertain; do not deploy")
    p.require(p.digest(call())==p.NEW,"Read-back mismatch; do not deploy")
    print("PASS: MBA V11.36 Gallery Rules published and read-back verified.")
    print("Candidate SHA256:",p.NEW)
    print("Backup:",folder)
    print("No tournament or Sigma data written.")
if __name__=="__main__":
    try:main()
    except Exception as e:print("STOP:",type(e).__name__,str(e).split("?")[0]);sys.exit(1)
