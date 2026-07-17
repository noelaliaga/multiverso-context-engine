#!/usr/bin/env python3
"""Valida la config del multiverso contra el último grafo (data/*.json).

Caza referencias rotas ANTES de que se pierdan en silencio: enlaces semánticos
(links.json), pins/overrides que apuntan a nodos inexistentes, y home_dirs de
contexts.json que ya no están en disco. Ese es el tipo de deriva que hace que un
sistema con ids-acoplados-a-rutas se pudra sin avisar.

    python3 validate.py     # exit 0 = coherente · exit 1 = hay referencias rotas
"""
import os, json, glob, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")


def all_node_ids():
    ids = set()
    for f in glob.glob(os.path.join(DATA, "*.json")):
        if os.path.basename(f) == "manifest.json":
            continue
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        for n in d.get("nodes", []):
            ids.add(n["id"])
    return ids


def load(name):
    p = os.path.join(HERE, name)
    try:
        return json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else {}
    except Exception as e:
        print(f"  (aviso: no se pudo leer {name}: {e})", file=sys.stderr)
        return {}


def main():
    ids = all_node_ids()
    if not ids:
        print("⚠ No hay data/ generado. Ejecuta `python3 extract.py` primero.")
        return 1

    problems = []

    # 1) enlaces semánticos: ambos extremos deben existir como nodo
    for l in load("links.json").get("links", []):
        for end in ("from", "to"):
            ref = l.get(end)
            if ref not in ids:
                problems.append(f"links: extremo '{end}' inexistente → {l.get('from')} -> {l.get('to')}")

    # 2) overrides: pins, hide, archive, y los mapas status/label/context
    ov = load("overrides.json")
    for key in ("pin", "hide", "archive"):
        for ref in ov.get(key, []):
            if ref not in ids:
                problems.append(f"overrides.{key}: nodo inexistente → {ref}")
    for key in ("status", "label", "context"):
        for ref in ov.get(key, {}):
            if ref not in ids:
                problems.append(f"overrides.{key}: nodo inexistente → {ref}")

    # 3) contexts: los home_dirs deben existir en disco
    for c in load("contexts.json").get("contexts", []):
        for hd in c.get("home_dirs", []):
            if not os.path.isdir(os.path.expanduser(hd)):
                problems.append(f"contexts[{c.get('id')}].home_dir no existe en disco → {hd}")

    if problems:
        print(f"✗ {len(problems)} referencia(s) rota(s):")
        for p in problems:
            print("  -", p)
        return 1
    print(f"✓ Config coherente: {len(ids)} nodos, 0 referencias rotas.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
