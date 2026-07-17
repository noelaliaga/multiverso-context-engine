# Multiverso — a context engine for AI coding agents

A small, dependency-free tool that gives AI coding agents (Claude Code, Cursor, and similar) **persistent, per-project context**. It maps a whole filesystem into a navigable graph and injects a managed "where you are" block into each project's `CLAUDE.md`, so any session opened in that folder boots already knowing the project's identity, its recent sessions, and where to pick up.

Built in Python, standard library only. No frameworks, no external services.

> Context engineering, not prompt engineering: most of an AI system's quality comes not from the model but from *what you feed it before it answers*. This tool automates feeding the right context to the right session.

---

## The problem

AI coding agents scope their memory to the current working directory. When you work across many repositories, every new session starts **cold** — it doesn't know the project's state, the decisions already made, or what you were doing last. You end up re-explaining context by hand, and mixing up projects.

## What it does

Four small programs, each with one job:

| Script | Role | Input → Output |
|---|---|---|
| `extract.py` | **Map** the filesystem into a graph | disk → `data/*.json` + `manifest.json` |
| `build.py` | **Render** the graph into a self-contained HTML map | `data/` + template → `multiverso.html` |
| `context_bootstrap.py` | **Inject** a per-context block into each project's `CLAUDE.md` | `contexts.json` + memory store → managed blocks in `CLAUDE.md` |
| `validate.py` | **Check** the config is coherent (no broken references) | config + `data/` → report, exit 1 on problems |

The design is layered: a *raw* layer (what the extractor sees on disk), a *curated* layer (`overrides.json` — human corrections that win over the extractor), and a *semantic* layer (`links.json` — meaningful edges between nodes). The extractor proposes; the human overrides.

## Engineering notes

The interesting parts are the safety properties, because this tool **writes into files the agent reads on every session** — a silent failure here would quietly rot the context of every project.

- **Data is data, never code.** The managed block is inserted with a `re.sub` *replacement function* (a lambda), not a replacement string. A replacement string would interpret backslashes in the content (e.g. a session title containing `\d`) as group references and raise `re.error`. Same failure family as SQL injection and XSS: user data must never land in a code position. Covered by a test.
- **Write-if-changed (idempotent).** `context_bootstrap.write_block` skips the write entirely when the new content equals the old, so unchanged files keep their mtime — which keeps the mtime-based regeneration guard from defeating itself.
- **Fail loud, not silent.** Errors go to a log, never to `/dev/null`. The first run after this change surfaced a broken semantic link that had been invisible for weeks.
- **Sanity guard against catastrophic overwrite.** If a universe's node count drops by more than 50% versus the last run (e.g. a root folder was moved or emptied), `extract.py` aborts *without writing* and keeps the last good `data/`, plus a one-generation backup in `data/_prev/`.
- **A validator that catches drift.** `validate.py` cross-checks every semantic link, override, and home directory against the current graph and reports dangling references before they disappear silently.

## Quickstart

```bash
cp config.example.json config.json         # edit: your project roots (absolute paths)
cp contexts.example.json contexts.json     # edit: one context per working folder

python3 extract.py            # build the graph  -> data/
python3 build.py              # render the map   -> multiverso.html
python3 context_bootstrap.py  # inject per-context blocks into each CLAUDE.md
python3 validate.py           # verify config integrity

python3 test_context_bootstrap.py   # run the tests
python3 context_bootstrap.py --dry-run   # preview without writing
```

`context_bootstrap.py` only ever writes **between its own markers** inside a `CLAUDE.md`; it never touches human-authored content outside them.

## Status & limitations

This is a **personal tool**, shared as a portfolio piece — honestly, not as a polished product:

- The HTML visualization layer is not included in this public repo (it's being hardened; the current version interpolates node labels via `innerHTML`, an XSS vector that is fine locally but not for sharing).
- Node identifiers are coupled to filesystem paths, so renaming a folder can orphan references — which is exactly why `validate.py` exists.
- Config is single-file and hand-maintained; it works well at a few thousand nodes.

## Why this exists

I built this while teaching myself to build AI systems from zero. It's the piece I'm most proud of, because it turns a real limitation of AI coding agents (directory-scoped memory) into an architecture. The code is small on purpose; the value is in the design decisions and the safety properties above.

MIT licensed. Comments are in Spanish (my working language); the rest is English.
