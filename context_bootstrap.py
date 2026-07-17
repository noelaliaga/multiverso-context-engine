#!/usr/bin/env python3
"""Genera, por cada CONTEXTO (contexts.json), un bloque gestionado dentro del
CLAUDE.md de su carpeta-home, para que un chat abierto ahí arranque con SU contexto.

- Fuente de memorias: el store nativo de Claude (MEMORY.md + ficheros .md). NO se mueve nada.
- Últimas sesiones: se resumen de los .jsonl de ~/.claude/projects (SOLO metadatos: fecha,
  título=1er prompt truncado, nº mensajes). Nunca se vuelca contenido crudo ni secretos.
- Escribe SOLO entre marcadores MULTIVERSO:CTX → jamás toca contenido humano del CLAUDE.md.

Uso:  python3 context_bootstrap.py [--dry-run]
"""
import os, re, json, glob, sys

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
PROJECTS = os.path.join(HOME, ".claude", "projects")
MARK_START = "<!-- MULTIVERSO:CTX:START (autogenerado por MULTIVERSO/context_bootstrap.py — no editar a mano) -->"
MARK_END = "<!-- MULTIVERSO:CTX:END -->"
SESSIONS_PER_CTX = 3
# Scrubber endurecido (Security Guardian 12/07): secretos + PII de cliente (RGPD).
SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9\-]{8,}"                              # keys OpenAI/Anthropic (con guiones)
    r"|eyJ[A-Za-z0-9_\-]{20,}"                            # JWT
    r"|\b\d{8,10}:[A-Za-z0-9_\-]{30,}"                    # token de bot de Telegram
    r"|service_role|SUPABASE_SERVICE|OPENROUTER_API_KEY|BOT_TOKEN"
    r"|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"  # email (PII)
    r"|\+\d[\d\s().\-]{7,}\d"                             # teléfono internacional (PII)
    r"|\b\d{9,}\b"                                        # ristra larga de dígitos (tel/ID)
    r"|[A-Za-z0-9_\-]{32,})"                              # token/clave genérico largo
)


def load_cfg():
    with open(os.path.join(HERE, "contexts.json"), encoding="utf-8") as f:
        return json.load(f)


def load_retoma():
    """retoma.json = {context_id: "línea de dónde retomar"} — lo escribe /cierre-dia."""
    p = os.path.join(HERE, "retoma.json")
    if os.path.isfile(p):
        try:
            return json.load(open(p, encoding="utf-8"))
        except Exception:
            return {}
    return {}


def memory_store_dir(cfg):
    return os.path.expanduser(cfg["memory_store"])


def load_memory_hooks(store):
    """De MEMORY.md saca {nombre-fichero-sin-md: (titulo, hook)}."""
    hooks = {}
    idx = os.path.join(store, "MEMORY.md")
    if not os.path.isfile(idx):
        return hooks
    for line in open(idx, encoding="utf-8"):
        m = re.match(r"\s*-\s*\[([^\]]+)\]\(([^)]+)\)\s*—\s*(.+)", line)
        if not m:
            continue
        titulo, fichero, hook = m.group(1), m.group(2), m.group(3).strip()
        name = re.sub(r"\.md$", "", os.path.basename(fichero))
        hooks[name] = (titulo, hook)
    return hooks


def first_user_prompt(path):
    """Primer prompt real de usuario + cwd + timestamps + nº mensajes (metadatos)."""
    cwd, first, ts_first, ts_last, nmsg = None, None, None, None, 0
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                if o.get("type") not in ("user", "assistant"):
                    continue
                ts = o.get("timestamp")
                if ts:
                    ts_first = ts_first or ts
                    ts_last = ts
                if o.get("cwd") and not cwd:
                    cwd = o["cwd"]
                nmsg += 1
                if first is None and o.get("type") == "user":
                    msg = o.get("message") or {}
                    c = msg.get("content")
                    txt = c if isinstance(c, str) else (
                        c[0].get("text") if isinstance(c, list) and c and isinstance(c[0], dict) and c[0].get("type") == "text" else None)
                    if txt and not txt.startswith(("<", "[Request interrupted", "Caveat:")):
                        first = " ".join(txt.split())[:90]
    except Exception:
        return None
    if not cwd:
        return None
    return {"cwd": cwd, "title": first or "(sin título)", "ts": ts_last or ts_first or "", "nmsg": nmsg}


def scan_sessions():
    out = []
    for path in glob.glob(os.path.join(PROJECTS, "*", "*.jsonl")):
        info = first_user_prompt(path)
        if info:
            out.append(info)
    return out


def match_ctx(cwd, contexts):
    """Asigna una sesión a un contexto por prefijo de home_dir (el más largo gana)."""
    best, blen = None, -1
    for c in contexts:
        for hd in c["home_dirs"]:
            if (cwd == hd or cwd.startswith(hd.rstrip("/") + "/")) and len(hd) > blen:
                best, blen = c, len(hd)
    return best


def scrub(s):
    return SECRET_RE.sub("···", s)


def build_block(ctx, cfg, hooks, sessions):
    L = [MARK_START, "", f"## 🌐 Contexto: {ctx['nombre']}", "", f"> {ctx['identidad']}", ""]
    gb = cfg.get("global_bootstrap")
    if gb:
        L.append(f"**🧭 Bootstrap del ecosistema:** lee primero `{gb}` (mapa global: componentes y estados, fuentes de verdad, gobernanza).")
        L.append("")
    # memorias del contexto + globales
    mem_names = list(dict.fromkeys(ctx.get("memorias", []) + cfg.get("globals", [])))
    L.append("**Memorias de este contexto** (léelas si necesitas profundidad):")
    for n in mem_names:
        titulo, hook = hooks.get(n, (n, ""))
        tag = " · _global_" if n in cfg.get("globals", []) else ""
        L.append(f"- **{titulo}**{tag} — {hook}" if hook else f"- **{titulo}**{tag}")
    L.append("")
    # últimas sesiones (metadatos)
    L.append("**Últimas sesiones en este contexto:**")
    if sessions:
        for s in sessions[:SESSIONS_PER_CTX]:
            fecha = (s["ts"] or "")[:10]
            L.append(f"- `{fecha}` — {scrub(s['title'])} _({s['nmsg']} msgs)_")
    else:
        L.append("- (aún sin sesiones registradas en este contexto)")
    L.append("")
    retoma = load_retoma().get(ctx["id"])
    if retoma:
        L.append(f"**Retoma por aquí:** {scrub(retoma)}")
    else:
        L.append("**Retoma por aquí:** _(lo actualiza `/cierre-dia` al terminar cada sesión)_")
    L.append("")
    L.append(f"> Bootstrap generado por MULTIVERSO. Regenéralo con `python3 MULTIVERSO/context_bootstrap.py`.")
    L.append(MARK_END)
    return "\n".join(L)


def write_block(claude_md_path, block, dry):
    existing = ""
    if os.path.isfile(claude_md_path):
        existing = open(claude_md_path, encoding="utf-8").read()
    has_start, has_end = MARK_START in existing, MARK_END in existing
    if has_start and has_end:
        # lambda → `block` se inserta LITERAL. Sin lambda, re.sub interpreta las
        # barras invertidas de `block` (p.ej. un "\d" en un título de sesión) como
        # referencias a grupos y lanza re.error. Datos como datos, nunca como código.
        new = re.sub(re.escape(MARK_START) + r".*?" + re.escape(MARK_END),
                     lambda _m: block, existing, flags=re.S)
    elif has_start != has_end:
        # Solo un marcador presente = fichero corrupto (edición manual accidental).
        # No empeorar: no escribir un segundo bloque. Avisar para revisión humana.
        return "SALTADO (marcador huérfano — revisar a mano)"
    elif existing.strip():
        new = existing.rstrip() + "\n\n" + block + "\n"
    else:
        new = block + "\n"
    if new == existing:
        return "sin cambios"  # write-if-changed: no tocar el fichero (ni su mtime) si nada cambió
    if dry:
        return "DRY (cambiaría)"
    os.makedirs(os.path.dirname(claude_md_path), exist_ok=True)
    with open(claude_md_path, "w", encoding="utf-8") as f:
        f.write(new)
    return "escrito"


def main():
    dry = "--dry-run" in sys.argv
    cfg = load_cfg()
    hooks = load_memory_hooks(memory_store_dir(cfg))
    sessions = scan_sessions()
    for ctx in cfg["contexts"]:
        cs = sorted([s for s in sessions if match_ctx(s["cwd"], cfg["contexts"]) and match_ctx(s["cwd"], cfg["contexts"])["id"] == ctx["id"]],
                    key=lambda x: x["ts"], reverse=True)
        block = build_block(ctx, cfg, hooks, cs)
        for hd in ctx["home_dirs"]:
            if not os.path.isdir(hd):
                print(f"  ⚠ {ctx['id']}: home_dir no existe → {hd}")
                continue
            res = write_block(os.path.join(hd, "CLAUDE.md"), block, dry)
            print(f"  {ctx['id']:9} · {res} · {hd}/CLAUDE.md · {len(cs)} sesiones")


if __name__ == "__main__":
    main()
