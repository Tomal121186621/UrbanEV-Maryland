#!/usr/bin/env python3
"""Extend the initial plans from three repeated days to N repeated days (default 7), as in the UrbanEV studies
(Adenaw and Lienkamp 2021: 10 days; Parishwad et al. 2026: 7 days). Each person's first-day chain is repeated,
shifted by 24 h per day. With --days 3 and no --mark-end the output must equal the input (self-test).
--mark-end appends " end" to the type of each plan's last activity: the model applies the charge-balance penalty
(end charge below starting charge) only at an activity whose type contains " end".
Usage: make_plans_7day.py in.xml.gz out.xml.gz [--days 7] [--mark-end]"""
import gzip, re, sys
src, dst = sys.argv[1], sys.argv[2]; N = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 7
T = re.compile(r'(start_time|end_time)="(\d+):(\d\d):(\d\d)"')
def secs(m): return int(m.group(2)) * 3600 + int(m.group(3)) * 60 + int(m.group(4))
def shift(line, k):
    def f(m):
        s = secs(m) + 86400 * k; return f'{m.group(1)}="{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"'
    return T.sub(f, line)
def attr(line, name):
    m = re.search(name + r'="(\d+):(\d\d):(\d\d)"', line); return None if not m else int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
def extend(body):
    """body: lines of one <plan>, activities and legs. Returns the N-day version."""
    acts = [i for i, l in enumerate(body) if "<activity" in l]
    if len(acts) < 2: return body
    t0 = attr(body[acts[0]], "end_time")
    close = next((i for i in acts[1:] if attr(body[i], "end_time") == t0 + 86400), None)   # home activity closing day 1
    if close is None:                                                                        # last activity of a one-day plan
        close = acts[-1]
        if attr(body[close], "end_time") is not None: return body
    day = body[1:close]                                                                       # legs and activities between the two homes
    start = attr(body[close], "start_time"); head = re.sub(r'\s*(start_time|end_time)="[^"]*"', "", body[close]).rstrip().rstrip("/>").rstrip()
    out = [body[0]]
    for d in range(N):
        out += [shift(l, d) for l in day]
        s = start + 86400 * d; e = t0 + 86400 * (d + 1)
        hm = lambda x: f"{x // 3600:02d}:{x % 3600 // 60:02d}:{x % 60:02d}"
        out.append(f'{head} start_time="{hm(s)}"' + (f' end_time="{hm(e)}"' if d < N - 1 else "") + " />\n")
    return out
MARK = "--mark-end" in sys.argv
def mark(body):
    for i in range(len(body) - 1, -1, -1):
        if "<activity" in body[i]:
            body[i] = re.sub(r'type="([^"]*)"', lambda m: f'type="{m.group(1)} end"', body[i], count=1); break
    return body
n = ch = 0
with gzip.open(src, "rt") as fi, gzip.open(dst, "wt") as fo:
    body = None
    for line in fi:
        if "<plan" in line and "</plan>" not in line: fo.write(line); body = []; continue
        if body is not None:
            if "</plan>" in line:
                new = extend(body); ch += new != body
                if MARK: new = mark(list(new))
                pass; n += 1; fo.writelines(new); fo.write(line); body = None
            else: body.append(line)
        else: fo.write(line)
print(f"{n:,} plans, {ch:,} changed, {N} days -> {dst}")
