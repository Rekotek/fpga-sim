"""Tests of tools/lessons/import_lessons.py on a small fake course tree.

uvx --with pytest pytest -q tools/lessons
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_lessons  # noqa: E402

MAKEFILE = """\
SRC = top.v core.v
sim: tb_top.v $(SRC)
\tiverilog -g2005 -o tb.vvp tb_top.v $(SRC)
top_pnr.json: top.json top.cst
\tnextpnr-himbaechel --vopt cst=top.cst
"""

COMMON_README = """\
# Lesson 04: shared files

```sh
cp lesson04_common/core.v lesson04_blink/
```
"""


def put(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def course(tmp_path: Path) -> Path:
    root = tmp_path / "fpga"
    # Lesson 04: the practice takes core.v from the shared folder by a README cp step.
    code = root / "lesson04" / "code"
    put(code / "common" / "README.md", COMMON_README)
    put(code / "common" / "core.v", "module core; endmodule\n")
    put(code / "blink" / "Makefile", MAKEFILE)
    put(code / "blink" / "top.v", "module top; core c(); endmodule\n")
    put(code / "blink" / "tb_top.v", "module tb_top; top t(); endmodule\n")
    put(code / "blink" / "top.cst", "IO_LOC clk 4;\n")
    put(code / "blink" / "top.sdc", "create_clock\n")
    put(code / "blink" / "fpgasim.json", '{"format": 1}\n')
    # Lessons outside 2-10 are not taken.
    for lesson in ("lesson00", "lesson11"):
        put(root / lesson / "code" / "tone" / "top.v", "module top; endmodule\n")
    return root


def test_общий_файл_доезжает_по_cp_и_общая_папка_не_урок(course: Path, tmp_path: Path) -> None:
    examples = tmp_path / "examples"
    practices = import_lessons.import_lessons(course, examples, repo=tmp_path)
    assert [p.name for p in practices] == ["lesson04_blink"]
    assert sorted(p.name for p in examples.iterdir()) == ["lesson04_blink"]
    files = sorted(p.name for p in (examples / "lesson04_blink").iterdir())
    assert files == ["core.v", "tb_top.v", "top.cst", "top.v"]


def test_старые_файлы_схемы_удаляются_expect_и_fpgasim_остаются(course: Path, tmp_path: Path) -> None:
    target = tmp_path / "examples" / "lesson04_blink"
    put(target / "old.v", "module old; endmodule\n")
    put(target / "expect.json", "{}\n")
    put(target / "fpgasim.json", '{"format": 1, "parts": []}\n')
    import_lessons.import_lessons(course, tmp_path / "examples", repo=tmp_path)
    assert not (target / "old.v").exists()
    assert (target / "expect.json").read_text(encoding="utf-8") == "{}\n"
    assert (target / "fpgasim.json").read_text(encoding="utf-8") == '{"format": 1, "parts": []}\n'


def test_нехватка_файла_ничего_не_меняет(course: Path, tmp_path: Path) -> None:
    (course / "lesson04" / "code" / "common" / "core.v").unlink()
    target = tmp_path / "examples" / "lesson04_blink"
    put(target / "top.v", "module top; // old\nendmodule\n")
    with pytest.raises(SystemExit, match=r"lesson04_blink: нет core\.v"):
        import_lessons.import_lessons(course, tmp_path / "examples", repo=tmp_path)
    assert sorted(p.name for p in target.iterdir()) == ["top.v"]
    assert "old" in (target / "top.v").read_text(encoding="utf-8")


def test_нет_уроков_02_10(tmp_path: Path) -> None:
    put(tmp_path / "fpga" / "lesson11" / "code" / "tone" / "top.v", "module top; endmodule\n")
    with pytest.raises(SystemExit, match="нет практик уроков 02–10"):
        import_lessons.import_lessons(tmp_path / "fpga", tmp_path / "examples", repo=tmp_path)


def test_переведённый_урок_не_заменяется_русским_без_флага(course: Path, tmp_path: Path) -> None:
    put(course / "lesson04" / "code" / "blink" / "top.v", "// Урок 4\nmodule top; core c(); endmodule\n")
    target = tmp_path / "examples" / "lesson04_blink"
    put(target / "top.v", "// Lesson 4\nmodule top; core c(); endmodule\n")
    with pytest.raises(SystemExit, match=r"решение 264[\s\S]*lesson04_blink/top\.v"):
        import_lessons.import_lessons(course, tmp_path / "examples", repo=tmp_path)
    assert "Lesson 4" in (target / "top.v").read_text(encoding="utf-8")
    import_lessons.import_lessons(course, tmp_path / "examples", repo=tmp_path, replace_translations=True)
    assert "Урок 4" in (target / "top.v").read_text(encoding="utf-8")
