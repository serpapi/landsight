"""landsight: search Google Jobs, Indeed, Glassdoor and LinkedIn at once, score every listing against your CV and flags, and track what you apply to."""

import argparse
from importlib.metadata import version


def main():
    ap = argparse.ArgumentParser(prog="landsight", description=__doc__)
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("serve", help="run the app (the default)")
    s.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to reach it from other machines; it has no login, so anyone who can reach it sees your CV and can spend your searches")
    s.add_argument("--port", type=int, default=8812)
    s.add_argument("--no-open", action="store_true", help="don't open a browser")
    q = sub.add_parser("search", help="search from the terminal and print the ranked list")
    q.add_argument("query")
    q.add_argument("--where", default="United States", help='places and groups, ";" between them: "Europe; Austin, Texas, United States"')
    q.add_argument("--remote", action="store_true", help="remote jobs only")
    q.add_argument("--grade", action="store_true", help="also grade the best matches against the CV saved in the app, as many as the auto-grade setting (60 by default)")
    q.add_argument("--top", type=int, default=20)
    q.add_argument("--pages", type=int, help="pages to read from each board; every page if left out")
    r = sub.add_parser("refresh", help="read the boards again for every saved search and say what is new; for a daily cron")
    r.add_argument("--grade", action="store_true", help="also grade the new listings, best first, as many as the auto-grade setting (60 by default)")
    sub.add_parser("recheck", help="re-run the code checks on every saved grade, from the model's kept answers; no model calls")
    ap.add_argument("--version", action="version", version=f"landsight {version('landsight')}")
    args = ap.parse_args()

    if args.cmd == "search":
        return search(args)
    if args.cmd == "refresh":
        return refresh(args)
    if args.cmd == "recheck":
        return recheck()
    from .app import serve
    serve(getattr(args, "host", "127.0.0.1"), getattr(args, "port", 8812), open_browser=not getattr(args, "no_open", False))


def search(args):
    from . import pipeline, score, store
    from .paths import grade_batch

    from .places import label
    typed = [p.strip() for p in args.where.split(";") if p.strip()]
    sid = store.new_search(args.query, label(typed, args.remote), "", args.pages, typed, args.remote)

    def say(stage=None, note=None, sources=None, **_):
        if note:
            print(f"{stage:10} {note}")
        for src in sources or []:
            print(f"{'':10} {src['source']}: {src['count'] if src['ok'] else src.get('note', 'failed')}")

    try:
        r = pipeline.run_search(sid, say)
    except pipeline.NoKey as e:
        raise SystemExit(str(e))
    store.update_search(sid, state="done", stage="done", calls=r["calls"], cached=r["cached"], note=f"{r['jobs']} jobs")
    if args.grade:
        try:
            g = pipeline.grade_search(sid, say, limit=grade_batch())
        except pipeline.CantGrade as e:
            g = {"failed": [str(e)]}
        for f in g["failed"]:
            print("  not graded:", f)
        if g.get("left"):
            print(f"{'grade':10} {g['graded']} best matches graded; {g['left']} more wait. Grade them from the search's page, a batch at a time.")
    p = store.profile()
    prefs = store.get_kv("prefs", score.DEFAULT_PREFS)
    grades = store.grades(store.grade_key(p))
    ranked = []
    for j in store.jobs(sid):
        g = grades.get(j["id"])
        s = score.scores(j, p, g)
        if not score.blocked(j, s, p, g, prefs["musts"]):
            ranked.append((score.total(s, prefs["weights"], prefs["unknown"]), j, g))
    ranked.sort(key=lambda x: -x[0])
    for total, j, g in ranked[:args.top]:
        sym = {"USD": "$", "GBP": "£", "EUR": "€"}.get(j["pay"]["currency"], j["pay"]["currency"] + " ") if j["pay"] else ""
        pay = f"{sym}{j['pay']['min'] // 1000}K–{j['pay']['max'] // 1000}K" if j["pay"] else ""
        print(f"{total:>3}  {j['title'][:52]:52}  {j['company'][:22]:22}  {j['location'][:20]:20}  {pay}")
    print(f"\n{r['jobs']} jobs, {r['calls']} searches spent ({r['cached']} from cache). `landsight serve` to browse and tune the weights.")


def refresh(args):
    from . import pipeline, store
    from .paths import grade_batch

    for s in [s for s in store.searches() if s["state"] == "done"]:
        try:
            r = pipeline.run_search(s["id"], fresh=True)
        except pipeline.NoKey as e:
            raise SystemExit(str(e))
        except Exception as e:
            print(f"{s['q']}, {s['location'] or 'anywhere'}: failed, {type(e).__name__}: {e}")
            continue
        store.update_search(s["id"], calls=(s["calls"] or 0) + r["calls"])
        line = f"{s['q']}, {s['location'] or 'anywhere'}: {r['new']} new of {r['jobs']}, {r['calls']} searches"
        if args.grade and r["new"]:
            try:
                g = pipeline.grade_search(s["id"], limit=grade_batch())
                line += f", {g['graded']} graded" + (f", {g['left']} more wait" if g["left"] else "")
            except pipeline.CantGrade as e:
                line += f", not graded: {e}"
        print(line)


def recheck():
    from . import store
    from .grade import recheck as check
    p = store.profile()
    key, changed = store.grade_key(p), 0
    for jid, g in store.grades(key).items():
        job = store.job(jid)
        if not job or "raw" not in g:
            continue
        new = check(g, job, p["cv_text"], p.get("eligibility"), p["wishes"])
        if any(new[k] != g[k] for k in ("asks", "fit", "gates", "wishes")):
            store.save_grade(jid, key, new)
            changed += 1
    print(f"{changed} grades changed")
