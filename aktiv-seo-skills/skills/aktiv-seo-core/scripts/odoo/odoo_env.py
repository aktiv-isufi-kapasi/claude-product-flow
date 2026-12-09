#!/usr/bin/env python3
"""Detect the Odoo version and inventory website-related modules from source paths.

Read-only. Standard library only.

Usage:
  python3 odoo_env.py --community ~/odoo/odoo-18.0 \
      --addons ~/projects/acme/custom_addons [--addons ...] \
      [--enterprise ~/odoo/enterprise-18.0] [--json]

Nothing is assumed: every path is checked, and the version comes from the
Community source (odoo/release.py). When no Community path is given, the
version is inferred from module manifests and reported as "inferred".
"""
from __future__ import annotations

import argparse
import ast
import collections
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from odoo_common import SUPPORTED_MAJORS, dump, major_from_release_py  # noqa: E402

WEBSITE_ROOTS = {"website", "website_sale", "website_blog", "website_event", "website_slides",
                 "website_forum", "website_hr_recruitment", "website_crm_partner_assign",
                 "website_customer", "website_livechat", "website_links", "http_routing"}


def read_manifest(mod_dir: Path):
    for name in ("__manifest__.py", "__openerp__.py"):
        f = mod_dir / name
        if f.is_file():
            try:
                return ast.literal_eval(_strip_comments(f.read_text(encoding="utf-8", errors="replace")))
            except Exception as e:
                return {"_error": f"{type(e).__name__}: {e}"}
    return None


def _strip_comments(src):
    # manifests are a dict literal possibly preceded by comments / encoding lines
    start = src.find("{")
    return src[start:] if start >= 0 else src


def list_modules(path: Path):
    mods = {}
    if not path.is_dir():
        return mods
    # an addons path holds module folders; also accept a single module folder
    candidates = [path] if (path / "__manifest__.py").is_file() else [p for p in path.iterdir() if p.is_dir()]
    for d in candidates:
        man = read_manifest(d)
        if man is None:
            continue
        mods[d.name] = {"path": str(d), "manifest": man}
    return mods


def module_summary(name, info):
    man = info["manifest"] if isinstance(info["manifest"], dict) else {}
    deps = man.get("depends", []) or []
    d = Path(info["path"])
    py_files = list(d.rglob("*.py"))
    xml_files = [p for p in d.rglob("*.xml") if "/i18n/" not in str(p)]
    routes = 0
    for f in py_files:
        try:
            routes += len(re.findall(r"@(?:http\.)?route\s*\(", f.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            pass
    layout_refs = 0
    for f in xml_files:
        try:
            t = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        layout_refs += len(re.findall(r"website\.layout|website_sale\.|website_blog\.|web\.frontend_layout", t))
    return {
        "name": name,
        "version": man.get("version"),
        "depends": deps,
        "website_related": bool(set(deps) & WEBSITE_ROOTS) or name.startswith("website") or "theme" in name,
        "is_theme": name.startswith("theme_") or man.get("category", "").lower().startswith("theme"),
        "routes": routes,
        "frontend_template_refs": layout_refs,
        "py_files": len(py_files),
        "xml_files": len(xml_files),
        "installable": man.get("installable", True),
        "manifest_error": man.get("_error") if isinstance(info["manifest"], dict) else None,
    }


def manifest_major(version):
    if not version or not isinstance(version, str):
        return None
    m = re.match(r"^(?:saas~)?(\d+)\.(\d+)\.", version)
    if m and int(m.group(1)) >= 8:
        return int(m.group(1))
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--community", help="Odoo Community source root (contains odoo-bin and addons/)")
    ap.add_argument("--enterprise", help="Odoo Enterprise addons path (optional)")
    ap.add_argument("--addons", action="append", default=[], help="custom/project addons path (repeatable)")
    ap.add_argument("--json", action="store_true", default=True)
    a = ap.parse_args()

    out = {"paths": {}, "version": None, "warnings": [], "custom_modules": [], "enterprise_website_modules": []}

    # --- community
    if a.community:
        c = Path(os.path.expanduser(a.community)).resolve()
        rel = c / "odoo" / "release.py"
        info = {"path": str(c), "exists": c.is_dir(), "release_py": rel.is_file(),
                "has_website_addon": (c / "addons" / "website").is_dir()}
        out["paths"]["community"] = info
        if rel.is_file():
            mm = major_from_release_py(rel.read_text(encoding="utf-8", errors="replace"))
            if mm:
                out["version"] = {"major": mm[0], "minor": mm[1], "source": "community odoo/release.py",
                                  "saas": "saas" in rel.read_text(errors="replace").split("version_info", 1)[1][:40]}
        else:
            out["warnings"].append("Community path has no odoo/release.py: is it the Odoo source root?")
        if not info["has_website_addon"]:
            out["warnings"].append("Community path has no addons/website: version facts cannot be re-verified from it.")

    # --- enterprise
    if a.enterprise:
        e = Path(os.path.expanduser(a.enterprise)).resolve()
        mods = list_modules(e)
        out["paths"]["enterprise"] = {"path": str(e), "exists": e.is_dir(), "modules": len(mods)}
        for n, i in sorted(mods.items()):
            s = module_summary(n, i)
            if s["website_related"]:
                out["enterprise_website_modules"].append({k: s[k] for k in ("name", "version", "depends", "routes")})
        majors = collections.Counter(manifest_major(i["manifest"].get("version")) for i in mods.values()
                                     if isinstance(i["manifest"], dict))
        majors.pop(None, None)
        if majors:
            out["paths"]["enterprise"]["manifest_majors"] = dict(majors)

    # --- custom addons
    all_custom_majors = collections.Counter()
    out["paths"]["addons"] = []
    for p in a.addons:
        pp = Path(os.path.expanduser(p)).resolve()
        mods = list_modules(pp)
        out["paths"]["addons"].append({"path": str(pp), "exists": pp.is_dir(), "modules": len(mods)})
        if pp.is_dir() and not mods:
            out["warnings"].append(f"No Odoo modules (folders with __manifest__.py) found in {pp}")
        for n, i in sorted(mods.items()):
            s = module_summary(n, i)
            s["addons_path"] = str(pp)
            s["manifest_major"] = manifest_major(s["version"])
            if s["manifest_major"]:
                all_custom_majors[s["manifest_major"]] += 1
            out["custom_modules"].append(s)

    if out["version"] is None and all_custom_majors:
        major = all_custom_majors.most_common(1)[0][0]
        out["version"] = {"major": major, "minor": 0, "source": "inferred from custom manifest versions (confirm with the user)"}
    if out["version"] is None:
        out["warnings"].append("Odoo version unknown: give --community, or ask the user which version (17, 18, 19 or 20).")
    else:
        major = out["version"]["major"]
        if major not in SUPPORTED_MAJORS:
            out["warnings"].append(f"Odoo {major} is outside the verified range 17-20.")
        mism = [m["name"] for m in out["custom_modules"] if m.get("manifest_major") and m["manifest_major"] != major]
        if mism:
            out["warnings"].append(f"{len(mism)} custom module(s) declare a different major version than {major}: "
                                   + ", ".join(mism[:15]))
        if "enterprise" in out["paths"]:
            em = out["paths"]["enterprise"].get("manifest_majors") or {}
            if em and major not in em:
                out["warnings"].append(f"Enterprise manifests are for {sorted(em)} but Community is {major}.")

    web = [m for m in out["custom_modules"] if m["website_related"]]
    out["summary"] = {
        "custom_modules": len(out["custom_modules"]),
        "website_related_custom_modules": len(web),
        "custom_routes": sum(m["routes"] for m in out["custom_modules"]),
        "themes": [m["name"] for m in out["custom_modules"] if m["is_theme"]],
    }
    dump(out)


if __name__ == "__main__":
    main()
