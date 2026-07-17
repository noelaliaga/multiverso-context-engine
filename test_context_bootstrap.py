#!/usr/bin/env python3
"""Tests de context_bootstrap.write_block — el punto donde se escriben los CLAUDE.md.

Sin frameworks: un test es solo código que ejercita tu código con entradas concretas
y comprueba (assert) que el resultado es el esperado. Si algo se rompe en el futuro,
esto lo grita ANTES de que corrompa un fichero real.

    python3 test_context_bootstrap.py
"""
import os, tempfile
import context_bootstrap as cb

START, END = cb.MARK_START, cb.MARK_END
tests = []
def test(fn): tests.append(fn); return fn


@test
def titulo_malicioso_no_crashea():
    # Un título de sesión con "\d" (un prompt real como "arregla la regex \d{9}")
    # solía lanzar re.error. Ahora debe insertarse literal, sin romper.
    existing = f"# Mi proyecto\nHumano arriba\n{START}\nviejo\n{END}\nHumano abajo\n"
    block = f"{START}\n- arregla la regex \\d{{9}} del scrubber\n{END}"
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "CLAUDE.md")
        open(p, "w").write(existing)
        res = cb.write_block(p, block, dry=False)
        out = open(p).read()
    assert res == "escrito", res
    assert "arregla la regex \\d{9}" in out
    assert "Humano arriba" in out and "Humano abajo" in out  # contenido humano intacto
    assert "viejo" not in out  # el bloque viejo se reemplazó


@test
def write_if_changed_no_reescribe():
    # Si el bloque nuevo == lo que ya hay, no se debe tocar el fichero (ni su mtime).
    block = f"{START}\ncontenido\n{END}"
    existing = f"Cabecera humana\n\n{block}\n"
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "CLAUDE.md")
        open(p, "w").write(existing)
        res = cb.write_block(p, block, dry=False)
    assert res == "sin cambios", res


@test
def marcador_huerfano_no_empeora():
    # Falta el MARK_END (edición manual accidental) → NO añadir un segundo bloque.
    existing = f"Humano\n{START}\nmedio bloque sin cierre\n"
    block = f"{START}\nnuevo\n{END}"
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "CLAUDE.md")
        open(p, "w").write(existing)
        res = cb.write_block(p, block, dry=False)
        out = open(p).read()
    assert "SALTADO" in res, res
    assert out == existing  # no se tocó nada


@test
def fichero_nuevo_recibe_bloque():
    block = f"{START}\ncontenido\n{END}"
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "CLAUDE.md")  # no existe aún
        res = cb.write_block(p, block, dry=False)
        out = open(p).read()
    assert res == "escrito", res
    assert block in out


if __name__ == "__main__":
    fails = 0
    for t in tests:
        try:
            t()
            print(f"  ✓ {t.__name__}")
        except AssertionError as e:
            fails += 1
            print(f"  ✗ {t.__name__}  →  {e}")
        except Exception as e:
            fails += 1
            print(f"  ✗ {t.__name__}  →  ERROR: {type(e).__name__}: {e}")
    print(f"\n{'TODOS OK ✓' if not fails else str(fails) + ' FALLO(S) ✗'}  ({len(tests)} tests)")
    raise SystemExit(1 if fails else 0)
