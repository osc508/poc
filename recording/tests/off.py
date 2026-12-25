import sys, json, subprocess, time, os
sys.path.insert(0, os.path.expanduser("~/osc508/spec/acid-test/runner"))
from run import client
subprocess.run(["open", "-g", "x-apple.systempreferences:com.apple.Accessibility-Settings.extension?AX_FEATURE_VOICEOVER"])
for _ in range(10):
    time.sleep(1)
    p = subprocess.run(["pgrep", "-x", "System Settings"], capture_output=True, text=True).stdout.split()
    if not p: continue
    ax = client()
    def q(**k): ax.stdin.write(json.dumps(k) + "\n"); ax.stdin.flush(); return json.loads(ax.stdout.readline())
    q(cmd="attach", pid=int(p[0])); v = [(i, e["attrs"].get("AXValue")) for i, e in enumerate(q(cmd="dump")["elements"]) if e["attrs"].get("AXIdentifier") == "AX_VOICEOVER_ENABLED"]
    print(v)
    if v and str(v[0][1]) == "1": print("press", q(cmd="perform", element=v[0][0], action="AXPress"))
    ax.stdin.close()
    if v: break
time.sleep(2); print("VoiceOver running:", subprocess.run(["pgrep", "-x", "VoiceOver"], capture_output=True, text=True).stdout.strip() or "no")
