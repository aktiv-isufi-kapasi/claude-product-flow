#!/usr/bin/env python3
"""Compare two odoo_live_probe.py JSON outputs (before / after a deploy, module
upgrade or Odoo migration) and list what changed. Standard library only.

Usage:
  python3 odoo_probe_diff.py before.json after.json [--json]

Reports: findings that appeared / disappeared / changed severity, and changes
in key facts: version, robots.txt text, sitemap counts and hosts, canonical,
robots meta, title and JSON-LD types of each probed page, product markup and
URL behaviour, exposure endpoints.
"""
from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path

ORDER = ["Critical", "High", "Medium", "Low", "Info"]


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def fkey(f):
    return (f.get("check"), f["id"])


def page_map(d):
    out = {}
    for p in (d.get("checks", {}).get("head", {}).get("pages") or []):
        url = p.get("url", "")
        path = "/" + url.split("://", 1)[-1].split("/", 1)[-1] if "://" in url else url
        out[path] = {k: p.get(k) for k in ("status", "canonical", "robots", "title", "jsonld_types", "description", "hreflang")}
        if out[path].get("canonical"):
            out[path]["canonical"] = ["/" + c.split("://", 1)[-1].split("/", 1)[-1] for c in out[path]["canonical"]]
        if out[path].get("hreflang"):
            out[path]["hreflang"] = sorted(h["hreflang"] for h in out[path]["hreflang"])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("before")
    ap.add_argument("after")
    a = ap.parse_args()
    b, c = load(a.before), load(a.after)
    res = {"before": a.before, "after": a.after, "regressions": [], "improvements": [], "changes": []}

    bf = {fkey(f): f for f in b.get("findings", [])}
    cf = {fkey(f): f for f in c.get("findings", [])}
    for k in sorted(set(cf) - set(bf), key=lambda k: ORDER.index(cf[k]["severity"])):
        f = cf[k]
        if f["severity"] != "Info":
            res["regressions"].append({"type": "new-finding", "check": k[0], "id": k[1], "severity": f["severity"], "message": f["message"]})
        else:
            res["changes"].append({"type": "new-info", "check": k[0], "id": k[1], "message": f["message"]})
    for k in sorted(set(bf) - set(cf)):
        res["improvements"].append({"type": "resolved-finding", "check": k[0], "id": k[1], "severity": bf[k]["severity"]})
    for k in set(bf) & set(cf):
        sb, sc = bf[k]["severity"], cf[k]["severity"]
        if sb != sc:
            (res["regressions"] if ORDER.index(sc) < ORDER.index(sb) else res["improvements"]).append(
                {"type": "severity-changed", "check": k[0], "id": k[1], "from": sb, "to": sc})
        if bf[k].get("count") != cf[k].get("count"):
            res["changes"].append({"type": "count-changed", "id": k[1], "from": bf[k].get("count"), "to": cf[k].get("count")})

    vb, vc = b.get("meta", {}).get("version_used"), c.get("meta", {}).get("version_used")
    if vb != vc:
        res["changes"].append({"type": "odoo-version", "from": vb, "to": vc})

    rb = (b.get("checks", {}).get("robots", {}) or {}).get("content", "")
    rc = (c.get("checks", {}).get("robots", {}) or {}).get("content", "")
    if rb != rc:
        diff = list(difflib.unified_diff(rb.splitlines(), rc.splitlines(), "robots.before", "robots.after", lineterm="", n=0))
        entry = {"type": "robots.txt", "diff": diff[:80]}
        removed_disallow = [l for l in diff if l.startswith("-Disallow")]
        added_disallow_all = any(l.strip() == "+Disallow: /" for l in diff)
        (res["regressions"] if added_disallow_all else res["changes"]).append(entry)
        if removed_disallow:
            res["changes"].append({"type": "robots-disallow-removed", "lines": removed_disallow})

    sb_, sc_ = b.get("checks", {}).get("sitemap", {}) or {}, c.get("checks", {}).get("sitemap", {}) or {}
    for k in ("status", "url_count", "hosts", "kinds", "kind", "lastmod_count"):
        if sb_.get(k) != sc_.get(k):
            entry = {"type": f"sitemap.{k}", "from": sb_.get(k), "to": sc_.get(k)}
            if k == "url_count" and isinstance(sb_.get(k), int) and isinstance(sc_.get(k), int) and sc_[k] < sb_[k] * 0.9:
                res["regressions"].append(entry)
            elif k == "status" and sc_.get(k) != 200:
                res["regressions"].append(entry)
            else:
                res["changes"].append(entry)

    pb, pc = page_map(b), page_map(c)
    for path in sorted(set(pb) | set(pc)):
        x, y = pb.get(path), pc.get(path)
        if x is None or y is None:
            res["changes"].append({"type": "page-probed", "path": path, "before": bool(x), "after": bool(y)})
            continue
        for k in x:
            if x[k] != y[k]:
                entry = {"type": f"page.{k}", "path": path, "from": x[k], "to": y[k]}
                bad = (k == "status" and y[k] != 200) or (k == "robots" and "noindex" in json.dumps(y[k]).lower() and "noindex" not in json.dumps(x[k]).lower()) \
                    or (k == "canonical" and not y[k]) or (k == "jsonld_types" and len(y[k] or []) < len(x[k] or [])) \
                    or (k == "hreflang" and len(y[k] or []) < len(x[k] or []))
                (res["regressions"] if bad else res["changes"]).append(entry)

    prb, prc = b.get("checks", {}).get("products", {}) or {}, c.get("checks", {}).get("products", {}) or {}
    for k in ("jsonld_types", "microdata_product", "missing_product_status", "category_path_probe"):
        if prb.get(k) != prc.get(k):
            res["changes"].append({"type": f"products.{k}", "from": prb.get(k), "to": prc.get(k)})
    eb = (b.get("checks", {}).get("exposure", {}) or {}).get("endpoints", {})
    ec = (c.get("checks", {}).get("exposure", {}) or {}).get("endpoints", {})
    for path in sorted(set(eb) | set(ec)):
        if (eb.get(path) or {}).get("status") != (ec.get(path) or {}).get("status"):
            res["changes"].append({"type": "endpoint", "path": path, "from": (eb.get(path) or {}).get("status"), "to": (ec.get(path) or {}).get("status")})

    res["summary"] = {"regressions": len(res["regressions"]), "improvements": len(res["improvements"]), "changes": len(res["changes"])}
    print(json.dumps(res, indent=2, ensure_ascii=False, default=str))
    sys.exit(1 if res["regressions"] else 0)


if __name__ == "__main__":
    main()
