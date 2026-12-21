#!/usr/bin/env python3
"""List everything in exported transcripts that might be sensitive, for a person to check.

    python3 transcripts/tools/scan.py transcripts/*.md

Each hit is printed with its file, line and a little context. Nothing is
changed. The rules err on the side of noise: a clean run doesn't prove a
transcript is safe, it only means none of these patterns matched.
"""
import collections
import re
import socket
import sys

RULES = {
    "credential": r"(?i)\b(api[_ -]?key|secret|passw(or)?d|passwd|bearer|private key|ssh-(rsa|ed25519)|"
                  r"credential|keychain|cookie|auth[_ -]?token|access[_ -]?token|session[_ -]?token|\.netrc|"
                  r"\.npmrc|\.pypirc|id_rsa|id_ed25519|gh auth token)\b",
    "token-shape": r"\b(sk-ant-|sk-[A-Za-z0-9]{20}|gh[pousr]_[A-Za-z0-9]{10}|github_pat_|AKIA[0-9A-Z]{12}|xox[abposr]-|"
                   r"AIza[0-9A-Za-z_-]{20}|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,})",
    "email": r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
    "machine-path": r"/Users/|/var/folders/|/private/tmp/claude|claude-501|henrycatalinismith(?!/)|"
                    r"Library/(Keychains|Cookies|Mail|Messages|Safari)",
    "ip-address": r"\b(?!127\.0\.0\.1\b)(?!0\.0\.0\.0\b)(\d{1,3}\.){3}\d{1,3}\b",
    "phone": r"(?<![\w.])\+?\d{1,3}[ -]?\(?\d{2,4}\)?[ -]\d{3,4}[ -]\d{3,4}(?![\w.])",
    "home-folder": r"~/(Desktop|Documents|Downloads|Pictures|Movies|Music|Library|\.ssh|\.aws|\.gnupg|\.config/gh)\b",
    "history": r"(?i)\b(zsh_history|bash_history|history\.db|atuin (search|history)|fish_history)\b",
    "process-list": r"(?m)^\s*(USER|UID)\s+PID\b|\blsof\b|\bps (aux|-ef|-axo)",
    "private-link": r"(?i)docs\.google|notion\.so|slack\.com/|figma\.com|dropbox|icloud|drive\.google",
    "device": r"(?i)\b(serial number|udid|hardware uuid|mac address|wi-?fi|ssid|MacBook|iPhone)\b",
}
ALLOWED_EMAILS = {"henry@catalinismith.se", "noreply@anthropic.com"}


def main(paths):
    host = socket.gethostname().split(".")[0]
    rules = dict(RULES, hostname=re.escape(host)) if len(host) > 3 else dict(RULES)
    compiled = {k: re.compile(v) for k, v in rules.items()}
    counts = collections.Counter()
    for path in paths:
        for no, line in enumerate(open(path, encoding="utf-8"), 1):
            for rule, rx in compiled.items():
                for m in rx.finditer(line):
                    hit = m.group(0)
                    if rule == "email" and (hit in ALLOWED_EMAILS or hit.split("@")[1] in ("example.com", "example.org")
                                            or re.search(r"\.(patch|tgz|js|ts|json|lock|git)$", hit)):
                        continue
                    if rule == "ip-address" and all(int(x) < 256 for x in hit.split(".")) is False:
                        continue
                    counts[rule] += 1
                    lo = max(m.start() - 60, 0)
                    print(f"{path}:{no}: [{rule}] …{line[lo:m.end() + 60].strip()}…")
    print("\n" + ", ".join(f"{k}: {v}" for k, v in counts.most_common()) if counts else "\nno hits", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])
