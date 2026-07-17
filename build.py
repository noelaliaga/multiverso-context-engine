#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build.py — inyecta data/*.json inline en la plantilla -> multiverso.html (autocontenido)."""
import os, json

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
DATA = os.path.join(HERE, CFG.get("output_dir", "data"))
TPL = os.path.join(HERE, CFG.get("template", "multiverso.template.html"))
OUT = os.path.join(HERE, CFG.get("html_output", "multiverso.html"))

def safe(s):
    # evita cerrar el <script> desde dentro del JSON
    return s.replace("</", "<\\/")

html = open(TPL, encoding="utf-8").read()

manifest = open(os.path.join(DATA, "manifest.json"), encoding="utf-8").read()
html = html.replace("/*__MANIFEST__*/", safe(manifest))

blocks = []
for u in json.loads(manifest)["universes"]:
    uid = u["id"]
    raw = open(os.path.join(DATA, uid + ".json"), encoding="utf-8").read()
    blocks.append('<script id="u-%s" type="application/json">%s</script>' % (uid, safe(raw)))
html = html.replace("<!--__UNIVERSE_DATA__-->", "\n".join(blocks))

with open(OUT, "w", encoding="utf-8") as f:
    f.write(html)

kb = os.path.getsize(OUT) / 1024
print("escrito %s (%.0f KB) con %d universos" % (OUT, kb, len(blocks)))
