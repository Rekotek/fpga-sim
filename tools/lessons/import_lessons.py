#!/usr/bin/env python3
"""Copy lessons 2-10 of the author's course into examples/lessons/ (spec section 2.7).

    python3 tools/lessons/import_lessons.py [--replace-translations] [course folder] [examples folder]
                                            defaults ~/fpga and examples/lessons of this repository

The course keeps one practice per folder, ``<course>/lessonNN/code/<practice>/`` (decision 190). The files of a
practice are found by the rules of ``flatten.py``: the practice Makefile, the README ``cp`` steps, the shared
folders. Only lessons 02 to 10 are taken (decision 103). For each practice ``lessonNN_<practice>`` the script
replaces the design files of the example (``.v``, ``.sv``, ``.vh``, ``.svh``, ``.cst``, ``.hex``, ``.mem``): the
old ones are removed, so a file deleted by the author does not stay. ``expect.json`` and ``fpgasim.json`` of the
example are not touched: the agent composes them from the comment at the start of ``top.v`` (decisions 103, 169).

When a practice of these lessons misses a file, has two different copies of one, or needs a file that ``make``
generates, the script names the problem and changes nothing: an example with a lost file would not build.

The lessons in this repository are English translations of the Russian course (decision 264). A course file with
Cyrillic text would replace a translated lesson file and bring the Russian back, so the script names such files and
changes nothing, unless ``--replace-translations`` is given: then translate the new files again.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flatten  # noqa: E402

LESSONS = range(2, 11)
EXAMPLES = flatten.REPO / "examples" / "lessons"
CYRILLIC = re.compile("[\u0400-\u04ff]")


def has_cyrillic(path: Path) -> bool:
    return bool(CYRILLIC.search(path.read_text(encoding="utf-8", errors="replace")))


def translated(practices: list[flatten.Practice], examples: Path) -> list[str]:
    """Lesson files that are translated here and would get Russian text from the course (decision 264)."""
    found = []
    for practice in practices:
        for name, source in sorted(practice.files.items()):
            target = examples / practice.name / name
            if not name.endswith(flatten.SIM_TYPES) or not target.is_file():
                continue
            if has_cyrillic(source) and not has_cyrillic(target):
                found.append(f"{practice.name}/{name}")
    return found


def problems(practice: flatten.Practice) -> list[str]:
    found = [f"нет {name}" for name in practice.missing]
    found += [f"создаёт make, в курсе нет {name}" for name in practice.generated]
    found += [f"неоднозначно {name}" for name in practice.ambiguous]
    return found


def lesson_practices(course: Path, repo: Path) -> list[flatten.Practice]:
    tree = flatten.Course(course)
    found = (tree.practice(n, d, repo) for n, d in tree.folders if n in LESSONS)
    return [p for p in found if p is not None]


def import_lessons(
    course: Path, examples: Path, repo: Path = flatten.REPO, replace_translations: bool = False
) -> list[flatten.Practice]:
    """Copy the design files of lessons 2-10 into ``examples``. Raises SystemExit and writes nothing on a problem."""
    practices = lesson_practices(course, repo)
    if not practices:
        raise SystemExit(f"в {course} нет практик уроков 02–10 (lessonNN/code/<практика>)")
    bad = [f"  {p.name}: {'; '.join(found)}" for p in practices if (found := problems(p))]
    if bad:
        raise SystemExit("уроки не перенесены, в курсе не хватает файлов:\n" + "\n".join(bad))
    russian = [] if replace_translations else translated(practices, examples)
    if russian:
        raise SystemExit(
            "уроки не перенесены: курс вернул бы русский текст в переведённые файлы (решение 264):\n  "
            + "\n  ".join(russian)
            + "\nчтобы всё равно заменить, запустите с --replace-translations и переведите файлы заново"
        )
    for practice in practices:
        target = examples / practice.name
        target.mkdir(parents=True, exist_ok=True)
        for old in target.iterdir():
            if old.is_file() and old.name.endswith(flatten.SIM_TYPES):
                old.unlink()
        for name, source in sorted(practice.files.items()):
            if name.endswith(flatten.SIM_TYPES):
                shutil.copyfile(source, target / name)
    return practices


def main(argv: list[str]) -> int:
    replace = "--replace-translations" in argv
    args = [a for a in argv if a != "--replace-translations"]
    course = Path(args[1]).expanduser() if len(args) > 1 else Path.home() / "fpga"
    examples = Path(args[2]).expanduser() if len(args) > 2 else EXAMPLES
    if not course.is_dir():
        print(f"нет папки курса {course}", file=sys.stderr)
        return 1
    practices = import_lessons(course, examples, replace_translations=replace)
    print(f"уроков перенесено: {len(practices)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
