#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
extract.py — Recorre el sistema real de Noel (solo lectura) y genera el grafo del
multiverso: un JSON por universo + manifest.json + _MULTIVERSE_INDEX.md por universo.

Sin dependencias (stdlib). No modifica nada fuera de ./data/ y ./ (indices).
Uso:  python3 extract.py            # todos los universos
      python3 extract.py escala_os  # solo uno (spike)
"""
import os, re, json, sys, datetime, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
OV = json.load(open(os.path.join(HERE, "overrides.json"), encoding="utf-8"))
DATA = os.path.join(HERE, CFG.get("output_dir", "data"))
os.makedirs(DATA, exist_ok=True)

EXCL_DIRS = set(CFG["exclude_dirs"])
EXCL_RE = re.compile(CFG["exclude_regex"])
CAP = CFG.get("context_cap", 280)
TEXT_EXT = (".md", ".txt", ".mdx")

# ---------- helpers ----------
def excluded(name):
    if name in EXCL_DIRS:
        return True
    if EXCL_RE.search(name):
        return True
    if name.startswith(".") and name not in (".claude",):
        return True
    return False

def clean_label(name):
    n = re.sub(r"^\d+[_\-.\s]*", "", name)
    n = n.replace("_", " ").replace("-", " ").strip()
    return (n[:1].upper() + n[1:]) if n else name

def classify(relpath, name, universe_id):
    p = ("/" + relpath + "/").lower()
    seg = name.lower()
    parent = relpath.rsplit("/", 1)[0].lower() if "/" in relpath else ""
    if universe_id == "claude_code":
        if "/agents/" in p or seg == "agents":
            return "agent"
        if "/skills/" in p or seg == "skills":
            return "skill"
        if "/commands" in p:
            return "sop"
    if parent.endswith("01_clientes") or parent.endswith("07_client_workspaces"):
        if name.isupper() or name.startswith("_"):
            return "client"
    if re.match(r"^\d\d[_\-]", name) and ("01_clientes" in p or "07_client_workspaces" in p):
        return "client_phase"
    if "subsistemas" in p or seg.endswith("_engine") or seg == "agency_system" or "product_factory" in p or "saas_engine" in p:
        return "subsystem"
    if seg == "agents" or "/agents/" in p or "02_roles" in p:
        return "agent"
    if seg == "skills" or "/skills/" in p:
        return "skill"
    if "sops" in p or "05_sops" in p or "procesos_empresariales" in p:
        return "sop"
    if "03_infoproductos" in p or "productos_publicos" in p or "product_factory" in p:
        return "infoproduct"
    if "08_web" in p or "web_system" in p or "09_web" in p or "web_tools" in p:
        return "web"
    if "automatizaciones" in p:
        return "automation"
    if "11_entregables" in p or "06_plantillas" in p or "delivery" in p or "dashboard" in p:
        return "deliverable"
    if re.match(r"^\d\d[_\-]", name):
        return "domain"
    return "folder"

def extract_context(dirpath):
    try:
        files = os.listdir(dirpath)
    except Exception:
        return "", "none"
    low = {f.lower(): f for f in files}
    base = os.path.basename(dirpath).lower()
    order, src_of = [], {}
    def push(fn, src):
        if fn and fn not in order:
            order.append(fn); src_of[fn] = src
    for cand, src in [("claude.md", "curado"), ("readme.md", "readme"),
                      ("readme_team.md", "readme"), ("00_start_here.md", "readme"),
                      (base + ".md", "doc"), ("index.md", "doc"), ("overview.md", "doc")]:
        if cand in low:
            push(low[cand], src)
    for f in files:
        if f.lower().endswith(".md") and (f.startswith("00") or f.upper().startswith("MAPA")
                                          or f.upper().startswith("README") or "OVERVIEW" in f.upper()):
            push(f, "doc")
    for f in sorted(files):
        if f.lower().endswith(TEXT_EXT):
            push(f, "doc")
    for c in order[:3]:
        try:
            txt = open(os.path.join(dirpath, c), encoding="utf-8", errors="ignore").read(4000)
        except Exception:
            continue
        heading = ""
        for l in txt.splitlines():
            l = l.strip()
            if not l:
                continue
            if l.startswith("#"):
                if not heading:
                    heading = re.sub(r"^#+\s*", "", l).strip().strip("*_`")
                continue
            l = re.sub(r"\*{1,}|`{1,}|^[>#|]+|\s[>#|]+", " ", l).strip()
            l = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", l)
            if len(l) > 25:
                sent = re.split(r"(?<=[.!?])\s", l)[0]
                pre = (heading + " — ") if heading and heading.lower() not in l.lower() else ""
                return (pre + sent)[:CAP], src_of[c]
        if heading:
            return heading[:CAP], src_of[c]
    return "", "none"

NOTABLE = (".md", ".mdx", ".html", ".htm", ".js", ".py", ".css", ".json", ".txt", ".csv", ".sh", ".ps1", ".bat")
FILE_HOST_TYPES = {"agent", "sop", "infoproduct", "web", "deliverable", "skill", "subsystem"}

def file_type(name, parent_type):
    ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
    if parent_type == "agent":
        return "agent"
    if parent_type == "skill":
        return "skill"
    if parent_type == "sop":
        return "sop"
    if ext in ("html", "htm"):
        return "infoproduct" if parent_type == "infoproduct" else "web"
    if ext in ("js", "py", "sh", "ps1", "bat", "css"):
        return "code"
    return "doc"

def file_context(fp):
    ext = fp.lower().rsplit(".", 1)[-1] if "." in fp else ""
    try:
        txt = open(fp, encoding="utf-8", errors="ignore").read(3000)
    except Exception:
        return ""
    if ext in ("html", "htm"):
        m = re.search(r"<title[^>]*>(.*?)</title>", txt, re.I | re.S) or re.search(r"<h1[^>]*>(.*?)</h1>", txt, re.I | re.S)
        if m:
            return re.sub(r"<[^>]+>", "", m.group(1)).strip()[:CAP]
        return ""
    # frontmatter YAML: usar description:
    if txt.lstrip().startswith("---"):
        fm = txt.split("---", 2)
        if len(fm) >= 3:
            md_desc = re.search(r"^description:\s*(.*)$", fm[1], re.M | re.I)
            if md_desc:
                val = md_desc.group(1).strip().strip("\"'")
                if val in (">", "|", ">-", "|-", ">+", "|+", ""):
                    lines = []
                    for l in fm[1][md_desc.end():].splitlines():
                        if not l.strip():
                            if lines:
                                break
                            continue
                        if re.match(r"^\s+\S", l):
                            lines.append(l.strip())
                        elif lines:
                            break
                    val = " ".join(lines)
                if val:
                    return val[:CAP]
    for l in txt.splitlines():
        l = l.strip()
        if not l:
            continue
        l = re.sub(r'^#+\s*|^//+\s*|^\*\s*|^"""|^\'\'\'|^;+\s*', "", l)
        l = re.sub(r"\*{1,}|`{1,}", "", l).strip()
        if len(l) > 15:
            return l[:CAP]
    return ""

def build_meta(dirpath, subdirs, files):
    htmls = [f for f in files if f.lower().endswith(".html")]
    docs = [f for f in files if f.lower().endswith((".md", ".json"))]
    meta = {"abs_path": dirpath}
    if subdirs:
        meta["carpetas"] = len(subdirs)
    if files:
        meta["archivos"] = len(files)
    if htmls:
        meta["html"] = htmls[:8]
    if docs:
        meta["docs"] = docs[:5]
    if any(f.lower() == "claude.md" for f in files):
        meta["has_claude_md"] = True
    return meta

# ---------- walk one universe ----------
def max_depth_for(rel, uni):
    md = uni.get("max_depth_default", CFG["max_depth_default"])
    for k, v in uni.get("max_depth_by_path", {}).items():
        if k.lower() in ("/" + rel + "/").lower():
            md = max(md, v)
    return md

def walk_universe(uni):
    root = os.path.normpath(uni["root"])
    uid = uni["id"]
    nodes = {}

    def relid(path):
        rel = os.path.relpath(path, root)
        if rel == ".":
            return uid, ""
        return uid + "/" + rel.replace(os.sep, "/"), rel.replace(os.sep, "/")

    stack = [(root, 0, None)]
    while stack:
        path, depth, parent = stack.pop()
        nid, rel = relid(path)
        if nid in nodes:
            continue
        try:
            entries = sorted(os.listdir(path))
        except Exception:
            entries = []
        subdirs = [e for e in entries if os.path.isdir(os.path.join(path, e)) and not excluded(e)]
        files = [e for e in entries if os.path.isfile(os.path.join(path, e)) and not excluded(e)]
        name = os.path.basename(path)
        is_root = parent is None
        ctx, src = extract_context(path)
        typ = "sistema" if is_root else classify(rel, name, uid)
        meta = build_meta(path, subdirs, files)
        status = "empty" if (not subdirs and not files) else "activo"
        nodes[nid] = {
            "id": nid, "parent": parent,
            "label": uni["name"] if is_root else clean_label(name),
            "type": typ, "depth": depth,
            "context": ctx or ("Carpeta: " + name),
            "context_source": src,
            "status": status, "meta": meta,
            "truncated": False, "pinned": False,
        }
        # promover archivos a nodos (carpetas hoja o de tipo "sus items son archivos")
        if not is_root and (not subdirs or typ in FILE_HOST_TYPES):
            notable = [f for f in files if f.lower().endswith(NOTABLE)]
            for f in notable[:40]:
                fp = os.path.join(path, f)
                fid = nid + "/" + f
                nodes[fid] = {
                    "id": fid, "parent": nid,
                    "label": clean_label(os.path.splitext(f)[0]),
                    "type": file_type(f, typ), "depth": depth + 1,
                    "context": file_context(fp) or ("Archivo: " + f),
                    "context_source": "archivo", "status": "activo",
                    "meta": {"abs_path": fp, "archivo": f}, "truncated": False, "pinned": False,
                    "children_count": 0,
                }
            if len(notable) > 40:
                nodes[nid]["meta"]["mas_archivos"] = len(notable) - 40
        md = max_depth_for(rel, uni)
        if depth < md:
            for d in subdirs:
                stack.append((os.path.join(path, d), depth + 1, nid))
        elif subdirs:
            nodes[nid]["truncated"] = True
            nodes[nid]["meta"]["mas_carpetas"] = len(subdirs)
    return nodes

# ---------- overrides ----------
CANON_PHASES = ["01_BRIEF", "02_ANALISIS", "03_BUYER_PERSONA", "04_PROPUESTA_VALOR",
                "05_ESTRATEGIA", "06_PLAN_ACCION", "07_CONTENIDO", "08_WEB",
                "09_AUTOMATIZACIONES", "10_ANALITICA", "11_ENTREGABLES", "12_DOCUMENTACION"]

def descendants(nodes, nid):
    out, stack = [], [nid]
    while stack:
        cur = stack.pop()
        for k, n in nodes.items():
            if n["parent"] == cur:
                out.append(k); stack.append(k)
    return out

def ensure_client_phases(nodes, uid):
    """Cada cliente muestra las 12 fases canonicas aunque falten (status empty)."""
    clients = [k for k, n in nodes.items() if n["type"] == "client"]
    for c in clients:
        for ph in CANON_PHASES:
            pid = c + "/" + ph
            if pid not in nodes:
                nodes[pid] = {
                    "id": pid, "parent": c, "label": clean_label(ph),
                    "type": "client_phase", "depth": nodes[c]["depth"] + 1,
                    "context": "Fase del pipeline (aun sin contenido).",
                    "context_source": "none", "status": "empty",
                    "meta": {"abs_path": os.path.join(nodes[c]["meta"].get("abs_path", ""), ph)},
                    "truncated": False, "pinned": False,
                }

def apply_overrides(nodes, uid):
    # hide
    for path in OV.get("hide", []):
        if path in nodes:
            for d in descendants(nodes, path):
                nodes.pop(d, None)
            nodes.pop(path, None)
    # archive -> reparent under synthetic _ARCHIVO
    for path in OV.get("archive", []):
        if path not in nodes:
            continue
        parent = nodes[path]["parent"] or uid
        arch = parent + "/_ARCHIVO"
        if arch not in nodes:
            nodes[arch] = {
                "id": arch, "parent": parent, "label": "Archivo",
                "type": "domain", "depth": nodes[path]["depth"],
                "context": "Piezas fuera de juego (no borradas del disco).",
                "context_source": "none", "status": "archived",
                "meta": {}, "truncated": False, "pinned": False,
            }
        nodes[path]["parent"] = arch
        nodes[path]["status"] = "archived"
        for d in descendants(nodes, path):
            nodes[d]["status"] = "archived"
    # status / label / context / pin
    for k, v in OV.get("status", {}).items():
        if k in nodes:
            nodes[k]["status"] = v
    for k, v in OV.get("label", {}).items():
        if k in nodes:
            nodes[k]["label"] = v
    for k, v in OV.get("context", {}).items():
        if k in nodes:
            nodes[k]["context"] = v
            nodes[k]["context_source"] = "curado"
    for k in OV.get("pin", []):
        if k in nodes:
            nodes[k]["pinned"] = True
    # add_nodes (semanticos)
    for a in OV.get("add_nodes", []):
        if a.get("universe") != uid:
            continue
        nodes[a["id"]] = {
            "id": a["id"], "parent": a.get("parent", uid),
            "label": a["label"], "type": a.get("type", "folder"),
            "depth": 1, "context": a.get("context", ""), "context_source": "curado",
            "status": a.get("status", "activo"), "meta": {}, "truncated": False,
            "pinned": a.get("pinned", False),
        }

# ---------- emit ----------
def finalize(nodes):
    # children_count
    kids = {}
    for n in nodes.values():
        kids[n["parent"]] = kids.get(n["parent"], 0) + 1
    for k, n in nodes.items():
        n["children_count"] = kids.get(k, 0) + (n["meta"].get("mas_carpetas", 0) if n["truncated"] else 0)
    edges = [{"from": n["parent"], "to": n["id"]} for n in nodes.values() if n["parent"]]
    return list(nodes.values()), edges

def write_index_md(uni, nodes):
    if uni.get("no_index"):
        return
    root_path = os.path.normpath(uni["root"])
    lines = [
        "<!-- GENERADO por MULTIVERSO/extract.py — NO editar a mano -->",
        "# _MULTIVERSE_INDEX — " + uni["name"],
        "",
        "> Indice navegable autogenerado del universo. Ruta: `" + root_path + "`",
        "> " + uni.get("sub", ""), "",
    ]
    children = {}
    for n in nodes:
        children.setdefault(n["parent"], []).append(n)
    byid = {n["id"]: n for n in nodes}
    root_id = uni["id"]

    def emit(nid, ind):
        for n in sorted(children.get(nid, []), key=lambda x: x["id"]):
            star = " ⭐" if n["pinned"] else ""
            st = "" if n["status"] == "activo" else f" [{n['status']}]"
            ctx = (" — " + n["context"]) if n["context"] else ""
            lines.append("  " * ind + f"- **{n['label']}**{star}{st} `({n['type']})`{ctx}")
            emit(n["id"], ind + 1)
    emit(root_id, 0)
    with open(os.path.join(root_path, "_MULTIVERSE_INDEX.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

def load_links():
    p = os.path.join(HERE, "links.json")
    if not os.path.isfile(p):
        return []
    try:
        return json.load(open(p, encoding="utf-8")).get("links", [])
    except Exception:
        return []

SANITY_MIN = 20  # por debajo de esto un universo es tan pequeño que el guard no aplica

def prev_node_counts():
    """Nodos por universo del último run (manifest.json) para el guard de sanidad."""
    p = os.path.join(DATA, "manifest.json")
    if not os.path.isfile(p):
        return {}
    try:
        m = json.load(open(p, encoding="utf-8"))
        return {u["id"]: u.get("stats", {}).get("nodes", 0) for u in m.get("universes", [])}
    except Exception:
        return {}

def backup_data():
    """Copia de UNA generación de data/*.json antes de sobrescribir (recuperación)."""
    bak = os.path.join(DATA, "_prev")
    try:
        if os.path.isdir(bak):
            shutil.rmtree(bak)
        os.makedirs(bak, exist_ok=True)
        for f in os.listdir(DATA):
            if f.endswith(".json"):
                shutil.copy2(os.path.join(DATA, f), os.path.join(bak, f))
    except Exception as e:
        print("  (aviso: no se pudo respaldar data/:", e, ")", file=sys.stderr)

def run(only=None, write_index=False):
    built = []  # (uni, node_list, edges)
    for uni in CFG["universes"]:
        if only and uni["id"] != only:
            continue
        if not os.path.isdir(uni["root"]):
            print("  MISSING:", uni["root"], file=sys.stderr); continue
        nodes = walk_universe(uni)
        ensure_client_phases(nodes, uni["id"])
        apply_overrides(nodes, uni["id"])
        node_list, edges = finalize(nodes)
        built.append((uni, node_list, edges))

    # ---- GUARD DE SANIDAD (fail-fast): no sobrescribir un mapa bueno con uno vaciado ----
    # Si una raíz se movió/vació (incidente del 13/07), walk_universe devuelve casi nada;
    # sin este guard, machacaría data/ con 4 nodos y build.py propagaría el mapa vacío.
    if not only:
        prev = prev_node_counts()
        for uni, node_list, _ in built:
            old_n, new_n = prev.get(uni["id"], 0), len(node_list)
            if old_n >= SANITY_MIN and new_n < old_n * 0.5:
                print(f"  ⚠ GUARD DE SANIDAD: '{uni['id']}' pasó de {old_n} a {new_n} nodos "
                      f"(caída >50%). ABORTO sin escribir — data/ del último run queda intacto. "
                      f"Causa probable: raíz movida/vaciada ({uni['root']}). "
                      f"Si el cambio es real, borra data/manifest.json y reejecuta.", file=sys.stderr)
                return
        backup_data()

    # ---- enlaces semanticos (Fase 4) — solo en run completo ----
    links_out = []
    if not only:
        idinfo = {}
        for uni, nl, _ in built:
            for n in nl:
                idinfo[n["id"]] = (uni["id"], n["label"])
        semmap = {}
        for l in load_links():
            f, t, kind = l.get("from"), l.get("to"), l.get("kind", "")
            if f in idinfo and t in idinfo:
                links_out.append({"from": f, "to": t, "kind": kind,
                                  "fromUni": idinfo[f][0], "toUni": idinfo[t][0]})
                semmap.setdefault(f, []).append({"to": t, "toUni": idinfo[t][0], "toLabel": idinfo[t][1], "kind": kind, "dir": "out"})
                semmap.setdefault(t, []).append({"to": f, "toUni": idinfo[f][0], "toLabel": idinfo[f][1], "kind": kind, "dir": "in"})
            else:
                print("  LINK ROTO:", f, "->", t, file=sys.stderr)
        for uni, nl, _ in built:
            for n in nl:
                if n["id"] in semmap:
                    n["sem"] = semmap[n["id"]]

    # ---- escribir ----
    manifest = []
    for uni, node_list, edges in built:
        out = {
            "universe": {k: uni[k] for k in ("id", "name", "kind", "accent", "size",
                         "pa", "pr", "tagline", "sub") if k in uni},
            "locked": uni.get("locked", False),
            "root": os.path.normpath(uni["root"]),
            "stats": {"nodes": len(node_list), "edges": len(edges),
                      "pinned": sum(1 for n in node_list if n["pinned"]),
                      "sem": sum(1 for n in node_list if n.get("sem"))},
            "nodes": node_list, "edges": edges,
        }
        with open(os.path.join(DATA, uni["id"] + ".json"), "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
        if write_index:
            write_index_md(uni, node_list)
        manifest.append({**out["universe"], "locked": uni.get("locked", False), "stats": out["stats"]})
        print(f"  {uni['id']:14} {len(node_list):5} nodos  {len(edges):5} edges  "
              f"{out['stats']['pinned']:3} pinned")
    with open(os.path.join(DATA, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"generated": datetime.date.today().isoformat(),
                   "universes": manifest, "links": links_out},
                  f, ensure_ascii=False, indent=1)
    total = sum(m["stats"]["nodes"] for m in manifest)
    print(f"  TOTAL {total} nodos · {len(manifest)} universos · {len(links_out)} enlaces semanticos · -> {DATA}")

if __name__ == "__main__":
    args = [a for a in sys.argv[1:]]
    write_index = "--index" in args
    args = [a for a in args if a != "--index"]
    only = args[0] if args else None
    run(only, write_index)
