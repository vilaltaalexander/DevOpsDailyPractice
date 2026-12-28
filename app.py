import math, os, random, re
from datetime import datetime, timedelta, timezone
import psycopg, yaml
from psycopg.rows import dict_row
from flask import Flask, jsonify, request, send_file

app = Flask(__name__)
Q = {q["id"]: q for q in yaml.safe_load(open("questions.yaml"))}
# Days until the next review at each stage (first step is 10 minutes)
STEPS = [10 / 1440, 1, 3, 7, 14, 30, 60]

def db():
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row)

with db() as c:
    c.execute("""CREATE TABLE IF NOT EXISTS progress (
        qid text PRIMARY KEY, category text NOT NULL, correct boolean NOT NULL,
        first_done timestamptz NOT NULL, last_done timestamptz NOT NULL,
        times_right int NOT NULL, times_wrong int NOT NULL,
        stage int NOT NULL, due timestamptz NOT NULL,
        prev_stage int NOT NULL, prev_due timestamptz)""")

def norm(s):
    s = re.sub(r"[\"‘’“”]", "'", s.strip().lstrip("$").strip())
    s = re.sub(r"\s*\|\s*(?=(sudo |grep|sort|uniq|head|tail|wc|awk))", " | ", s)
    s = re.sub(r"\bsudo ", "", s)
    return re.sub(r"\s+", " ", s)

def retention(row, now):
    """Ebbinghaus R = e^(-t/S), scaled so R is about 0.8 when a card is due."""
    age = (now - row["last_done"]).total_seconds() / 86400
    return math.exp(-age / (STEPS[row["stage"]] * 4.5))

def rows():
    with db() as c:
        return {r["qid"]: r for r in c.execute("SELECT * FROM progress")}

@app.after_request
def no_cache(resp):
    resp.headers["Cache-Control"] = "no-store"
    return resp

@app.get("/")
def index():
    return send_file("index.html")

@app.get("/api/next")
def next_question():
    cat, mode = request.args.get("category", "all"), request.args.get("mode", "smart")
    now, seen = datetime.now(timezone.utc), rows()
    pool = [i for i, q in Q.items() if cat in ("all", q["category"])]
    due = sorted((i for i in pool if i in seen and seen[i]["due"] <= now),
                 key=lambda i: retention(seen[i], now))
    new = [i for i in pool if i not in seen]
    random.shuffle(new)
    missed = [i for i in pool if i in seen and not seen[i]["correct"]]
    later = sorted((i for i in pool if i in seen), key=lambda i: seen[i]["due"])
    choices = {"smart": due or new or later, "due": due, "new": new,
               "missed": sorted(missed, key=lambda i: seen[i]["last_done"])}.get(mode, [])
    skip = request.args.get("last")
    if len(choices) > 1:
        choices = [i for i in choices if i != skip]
    counts = {"due": len(due), "new": len(new), "missed": len(missed)}
    if not choices:
        return jsonify(question=None, counts=counts)
    q = Q[choices[0]]
    return jsonify(question={k: q.get(k) for k in ("id", "category", "problem", "terminal")},
                   counts=counts)

def record(qid, right, override=False):
    now = datetime.now(timezone.utc)
    with db() as c:
        r = c.execute("SELECT * FROM progress WHERE qid=%s FOR UPDATE", (qid,)).fetchone()
        if override and (not r or r["correct"]):
            return
        stage = (r["prev_stage"] if override else r["stage"]) if r else 0
        due = (r["prev_due"] if override else r["due"]) if r else None
        prev_stage, prev_due = stage, due
        if not right:
            stage, due = 0, now + timedelta(days=STEPS[0])
        elif due is None or due <= now:  # early practice does not advance a card
            stage = min(stage + 1, len(STEPS) - 1)
            due = now + timedelta(days=STEPS[stage])
        c.execute("""INSERT INTO progress VALUES (%(q)s,%(cat)s,%(ok)s,%(now)s,%(now)s,
              %(r)s,%(w)s,%(s)s,%(due)s,%(ps)s,%(pd)s)
            ON CONFLICT (qid) DO UPDATE SET correct=%(ok)s, last_done=%(now)s,
              times_right=progress.times_right+%(r)s,
              times_wrong=progress.times_wrong+%(w)s-%(undo)s,
              stage=%(s)s, due=%(due)s, prev_stage=%(ps)s, prev_due=%(pd)s""",
            dict(q=qid, cat=Q[qid]["category"], ok=right, now=now, r=int(right),
                 w=int(not right), undo=int(override), s=stage, due=due,
                 ps=prev_stage, pd=prev_due))

@app.post("/api/answer")
def answer():
    data = request.get_json()
    q = Q[data["id"]]
    if data.get("override"):
        record(q["id"], True, override=True)
        return jsonify(correct=True)
    given = norm(data.get("command", ""))
    right = given == norm(q["answer"]) or any(
        re.fullmatch(p, given) for p in q.get("accept", []))
    record(q["id"], right)
    return jsonify(correct=right, answer=q["answer"], explain=q["explain"])

@app.get("/api/history")
def history():
    out = sorted(rows().values(), key=lambda r: r["last_done"], reverse=True)
    return jsonify([{**{k: r[k] for k in ("qid", "category", "correct", "times_right", "times_wrong")},
        **{k: r[k].isoformat() for k in ("first_done", "last_done", "due")}} for r in out])

@app.get("/api/categories")
def categories():
    return jsonify(sorted({q["category"] for q in Q.values()}))
