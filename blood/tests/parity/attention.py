"""Synthetic ordered retrieval and cache isolation. Run separately for each oracle."""
import ast
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

from schema import ROOT, _cortex_modules

BINARY = ROOT / "cortex-bin"
SOURCE = Path(os.environ["CORTEX_SRC"]).resolve()
MODEL = os.environ.get("CORTEX_BLOOD_MODEL", "")


def frame(query, op="get", timeout_ms=5000, ttl_ms=45000, **changes):
    req = dict(query=query, as_of="", task="", selection="diverse", limit=6, budget=900,
               weight=0., floor=.6, neighbors=20, depth=1, threshold=.16,
               skip=False, suppress_preferences=False)
    req.update(changes)
    return dict(op=op, timeout_ms=timeout_ms, ttl_ms=ttl_ms, request=req)


class Stream:
    def __init__(self, cmd, env):
        self.p = subprocess.Popen(cmd, env=env, stdin=-1, stdout=-1, text=True)

    def call(self, *args, **kwargs):
        self.p.stdin.write(json.dumps(frame(*args, **kwargs)) + "\n")
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        assert line, self.p.poll()
        return json.loads(line)

    def close(self):
        self.p.stdin.close()
        assert self.p.wait(timeout=10) == 0
        self.p.stdout.close()


def reference(db):
    Store, Retriever = _cortex_modules()
    store = Store(Path(db))
    for line in sys.stdin:
        r = json.loads(line)["request"]
        engine = Retriever(store, semantic_weight=r["weight"], semantic_pool=r["neighbors"],
                           semantic_floor=r["floor"])
        engine.density_budget_enabled = False
        engine.rerank_enabled = r.get("rerank", False)
        hits = engine.search(r["query"], limit=r["limit"], token_budget=r["budget"],
                             graph_depth=r["depth"], threshold=r["threshold"])
        print(json.dumps(dict(rows=[dict(id=h.memory["id"], score=h.score, cost=h.estimated_tokens)
                                    for h in hits])), flush=True)
    store.close()


def ids(result):
    return [r["id"] for r in result["rows"]]


def compare(store, db, env, add):
    source = ast.parse((ROOT / "docs/parity/model_graph.py").read_text())
    data = {n.targets[0].id: ast.literal_eval(n.value) for n in source.body
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
            and n.targets[0].id in ("docs", "queries")}
    uids = [add(text) for text in data["docs"]]
    if MODEL:
        from _cortex_bench_src.embeddings import get_embedder
        encoder = get_embedder(MODEL)
        for uid, text in zip(uids, data["docs"]):
            vector = encoder.embed_one(text)
            assert len(vector) == 384
            store.set_memory_embedding(uid, encoder.model_id, vector)
    for left, right in [(0, 5), (1, 2), (3, 4)]:
        assert store.add_edge(uids[left], uids[right], "related", evidence_type="manual")
    store._conn.commit()
    settings = [(0, .6, 0), (0, .6, 1)]
    if MODEL:
        settings += [(.25, .6, 1), (10., .45, 1), (2., .75, 0)]
    for weight, floor, depth in settings:
        results = []
        for label, cmd in (("python", [sys.executable, "-B", __file__, db]),
                           ("blood", [BINARY, "--attention", db])):
            elapsed, rows = [], []
            start = time.perf_counter()
            stream = Stream(cmd, env)
            try:
                for query, _ in data["queries"] * 2:
                    result = stream.call(query, weight=weight, floor=floor, depth=depth, ttl_ms=0)
                    elapsed.append((time.perf_counter() - start) * 1000)
                    assert result.get("state", "fresh") == "fresh", result.get("state")
                    rows.append(result["rows"])
                    start = time.perf_counter()
            finally:
                stream.close()
            results.append(rows)
            print(label, weight, floor, depth, "cold/median warm ms",
                  round(elapsed[0], 2), round(statistics.median(elapsed[1:]), 2), flush=True)
        for index, (expected, actual) in enumerate(zip(*results)):
            def slots(items):
                return [uids.index(h["id"]) for h in items]
            assert slots(expected) == slots(actual), (index, slots(expected), slots(actual))
            for x, y in zip(expected, actual):
                assert abs(x["score"] - y["score"]) < .00001, (index, x["score"], y["score"])
                assert x["cost"] == y["cost"], (x["cost"], y["cost"])


def reranking(store, db, env, add):
    add("Piston piston piston coupling.")
    add("A ceramic coupling with a piston and a large copper bearing.")
    add("Piston socket adapter.")
    add("Coupling bearing.")
    store._conn.commit()
    ref = Stream([sys.executable, "-B", __file__, db], env)
    native = Stream([BINARY, "--attention", db], env)
    try:
        changed = 0
        for query in ("piston coupling", "coupling bearing", "piston piston"):
            base = native.call(query, depth=0)
            expected = ref.call(query, depth=0, rerank=True)
            actual = native.call(query, depth=0, rerank=True)
            assert actual["state"] == "fresh" and len(actual["rows"]) >= 2
            assert ids(actual) == ids(expected)
            assert all(abs(a["score"]-b["score"]) < 1e-5
                       for a, b in zip(actual["rows"], expected["rows"]))
            before = {h["id"]: h["score"] for h in base["rows"]}
            changed += sum(h["score"] - before[h["id"]] > .001 for h in actual["rows"] if h["id"] in before)
        assert changed > 0
    finally:
        ref.close()
        native.close()


def diversity(store, db, env, add):
    grouped = [add(f"Galvanometer {part}", source_ref=f"Vault/Devices.md#{i}")
               for i, part in enumerate(("sensing coil assembly", "voltage scale indicator",
                                          "magnetic needle bearings"))]
    independent = add("Galvanometer brass chassis", source_ref="Vault/Cases.md")
    store._conn.commit()
    stream = Stream([BINARY, "--attention", db], env)
    try:
        rows = stream.call("galvanometer", depth=0)
        assert len(set(grouped).intersection(ids(rows))) == 2
        assert independent in ids(rows)
        assert not ids(stream.call("galvanometer", depth=0, budget=5))
    finally:
        stream.close()


def graph_and_trace(store, db, env, add):
    from _cortex_bench_src import near_miss
    c = store._conn
    root = add("Quartz beacon maintenance.")
    middle = add("Crimson pendulum housing.")
    leaf = add("Thermal valve actuator.")
    for x, y in [(root, middle), (middle, leaf)]:
        assert store.add_edge(x, y, "related", evidence_type="manual")
    c.commit()
    from _cortex_bench_src import path_finder

    def chain(a, b):
        result = subprocess.run([BINARY, "--read-db", db, "attention-path", json.dumps([a, b])],
                                text=True, capture_output=True, env=env, check=True, timeout=10)
        assert not result.stderr
        return json.loads(result.stdout)

    for a, b in [(root, leaf), (leaf, root), (root, root)]:
        assert chain(a, b) == path_finder.find(store, a, b).nodes
    query = "quartz beacon"
    version = c.execute("PRAGMA data_version").fetchone()[0]
    p = subprocess.run([BINARY, "--attention", db], env=dict(env, CORTEX_BLOOD_TRACE="stderr"),
                       text=True, capture_output=True, timeout=15, check=True,
                       input=json.dumps(frame(query, depth=2))+"\n")
    observed = json.loads(p.stdout)
    assert ids(observed) == [root, middle, leaf], (observed["state"], len(ids(observed)))
    trace = json.loads(p.stderr)
    assert trace["surface"] == "attention" and len(trace["stage_us"]) == 5
    assert len(trace["edges"]) == 4 and len(trace["candidates"]) == 3
    assert not any(v.lower() in p.stderr.lower() for v in [root, middle, leaf, "quartz", "pendulum", "thermal"])
    assert c.execute("PRAGMA data_version").fetchone()[0] == version
    stream = Stream([BINARY, "--attention", db], env)
    try:
        pair = stream.call(query)
        assert ids(pair) == [root, middle]
        assert near_miss.record(store, root, middle)
        assert ids(stream.call(query)) == [root]
        assert near_miss.release(store, root, middle)
        assert ids(stream.call(query)) == [root, middle]
        with c:
            c.execute("INSERT INTO access_log(memory_id,event,created_at) VALUES(?,'used',datetime('now'))", (root,))
        boosted = stream.call(query)
        assert abs(boosted["rows"][0]["score"]-pair["rows"][0]["score"]-.03*math.log(2)) < .00001
        with c:
            c.execute("UPDATE memories SET scope_json=? WHERE id=?", (json.dumps({"project":"other"}), middle))
        assert ids(stream.call(query, depth=2)) == [root]
        assert chain(root, leaf) == chain(middle, middle) == []
        assert stream.call(query, "hint", ttl_ms=1)["state"] == "queued"
        time.sleep(.015)
        assert stream.call(query)["state"] == "fresh"
    finally:
        stream.close()


def safety(store, db, env, add):
    c = store._conn
    pref = add("Lantern geometry uses copper rings.", kind="preference")
    alpha = add("Lantern geometry uses a brass wheel.", scope={"project": "alpha"})
    beta = add("Lantern geometry uses a silver wheel.", scope={"project": "beta"})
    mix = add("Lantern geometry uses plastic.", scope={"project": "alpha", "channel": "x"})
    scoped = add("Indigo ratchet specifications.", context_mode="context_dependent", scope={"project": "alpha"})
    wrong = add("Rose ratchet specifications.", context_mode="context_dependent", scope={"project": "beta"})
    old = add("Lantern geometry used wooden fittings.", valid_from="2011-01-01", valid_to="2012-01-01")
    due = add("Calibrate the observatory dome.", kind="prospective")
    with c:
        c.execute("INSERT OR REPLACE INTO prospective_items(memory_id,status,due_at,created_at,updated_at) VALUES(?,'open','2020-01-01',datetime('now'),datetime('now'))", (due,))
    client = Stream([BINARY, "--attention", db], dict(env, CORTEX_BLOOD_PROJECT="alpha"))
    try:
        q = "lantern geometry"
        call = client.call
        assert call(q, "hint")["state"] == "queued"
        assert call(q, "hint")["state"] == "duplicate"
        result = call(q)
        assert result["state"] == "joined", result["state"]
        assert {pref, alpha, due} <= set(ids(result)), len(result["rows"])
        assert not {beta, mix, old}.intersection(ids(result))
        with c:
            c.execute("INSERT INTO meta(key,value) VALUES('blood_privacy_pause','1')")
        assert not ids(call(q))
        with c:
            c.execute("DELETE FROM meta WHERE key='blood_privacy_pause'")
        assert alpha in ids(call(q))
        warm = []
        for _ in range(10):
            started = time.perf_counter()
            assert call(q)["state"] == "cached"
            warm.append((time.perf_counter() - started) * 1000)
        print("blood cache median ms", round(statistics.median(warm), 3), flush=True)
        assert scoped in ids(result) and wrong not in ids(result)
        assert scoped in ids(call("unrelated construction materials"))
        if MODEL:
            model_hits = call(q, weight=10., floor=.45)
            assert not {beta, wrong, mix, old}.intersection(ids(model_hits))
            assert scoped in ids(model_hits)
        for mode in ["density", "confidence"]:
            r = call(q, selection=mode)
            assert r["rows"] and sum(x["cost"] for x in r["rows"]) <= 900
            values = [x["score"] / (x["cost"] if mode == "density" else 1) for x in r["rows"]]
            assert values == sorted(values, reverse=True)
            assert values[-1] >= values[0] * (.35 if mode == "density" else .85)
        assert not ids(call("hello!")) and not ids(call(q, skip=True))
        assert pref not in ids(call(q, suppress_preferences=True))
        assert pref in ids(call(q))
        assert ids(call(q, as_of="2011-01-01")) == [old]
        assert call(q, as_of="2025-02-30")["state"] == "refused"
        assert not ids(call(q, budget=1))
        assert len(ids(call(q, task="email", limit=20))) <= 4
        assert len(ids(call("email lantern geometry", task="auto", limit=20))) <= 4
        assert call(q, "clear")["state"] == "cleared"
        assert call(q, "hint")["state"] == "queued"
        with c:
            c.execute("UPDATE memory_recall_memberships SET revoked_at=datetime('now') WHERE memory_id=?", (alpha,))
            c.execute("UPDATE prospective_items SET status='completed' WHERE memory_id=?", (due,))
        now = call(q)
        assert now["state"] == "fresh" and not {alpha, due}.intersection(ids(now))
        assert call(q)["state"] == "cached"
        with c:
            c.execute("UPDATE memories SET approval_state='unreviewed' WHERE id=?", (pref,))
        assert pref not in ids(call(q))
        with c:
            c.execute("UPDATE prospective_items SET status='open',due_at=strftime('%Y-%m-%dT%H:%M:%fZ','now','+0.5 seconds') WHERE memory_id=?", (due,))
        assert due not in ids(call(q))
        time.sleep(.55)
        after_due = call(q)
        assert after_due["state"] == "fresh" and due in ids(after_due)
        assert call(q, "clear")["state"] == "cleared"
        if MODEL:
            assert call(q, timeout_ms=1, weight=10.)["state"] == "timeout"
            assert call(q)["state"] == "fresh"
    finally:
        client.close()
    global_only = Stream([BINARY, "--attention", db], env)
    try:
        assert not {alpha, scoped, beta, mix, wrong}.intersection(ids(global_only.call("ratchet specifications")))
    finally:
        global_only.close()


def main():
    rev = subprocess.check_output(["git", "-C", SOURCE, "rev-parse", "HEAD"], text=True).strip()
    assert rev == "d084c8c95cda32f751a461fd72f43150e3ccfbcd" or SOURCE == ROOT.parent
    print("oracle", rev, flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        env = dict(HOME=tmp, HERMES_HOME=tmp, CORTEX_HOME=tmp, CORTEX_SRC=str(SOURCE),
                   CORTEX_LIVE_DISCOVERY="0", CORTEX_PYDEPS=tmp+"/missing", PATH="",
                   CORTEX_MODEL_DIR=MODEL or tmp+"/missing", CORTEX_BLOOD_MODEL=MODEL,
                   CORTEX_ORT_LIB=os.environ.get("CORTEX_ORT_LIB", ""), OPENBLAS_NUM_THREADS="1")
        os.environ.clear()
        os.environ.update(env)
        Store, _ = _cortex_modules()
        db = home / "attention.db"
        store = Store(db)
        db.chmod(0o600)

        def add(text, **kwargs):
            return store.add_memory(text, source_type="benchmark", source_category="TOOL_VERIFIED",
                                    approval_state="operator_approved", storage_policy="explicit", **kwargs)[0]
        try:
            compare(store, db, env, add)
            reranking(store, db, env, add)
            diversity(store, db, env, add)
            graph_and_trace(store, db, env, add)
            safety(store, db, env, add)
        finally:
            store.close()
    print("PASS: attention")


if __name__ == "__main__":
    reference(sys.argv[1]) if len(sys.argv) > 1 else main()
