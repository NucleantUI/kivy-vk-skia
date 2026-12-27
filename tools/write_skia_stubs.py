# Writes the stubs of a module made with pybind11, with pybind11-stubgen:
#
#     python write_skia_stubs.py skia <folder the module is in> <folder>
#
# and ``<folder>/skia-stubs`` holds them. skia-python has no stubs of its
# own. What pybind11-stubgen writes is taken as it is, but for what a type
# checker cannot read:
#
# - a member whose name is a word of Python's (``def``) cannot be written
#   down, and is left out;
# - a name of C++ that pybind11 put in a signature in place of the class of
#   the module (``SkPixmap`` for ``Pixmap``) is that class, or ``typing.Any``
#   when the module has none of that name;
# - an argument without a default after one that has a default, which
#   pybind11 takes and Python does not, is one given by its name.
#
# The stubs that are written parse, or nothing is written.

from __future__ import annotations

import ast
import io
import keyword
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tokenize
from pathlib import Path

#: How pybind11-stubgen says that a name in a signature is not one it knows.
UNKNOWN: re.Pattern[str] = re.compile(r"Can't find/import '(\w+)'")

#: A definition of something whose name is a word of Python's.
DEFINED: re.Pattern[str] = re.compile(r'^(\s*)def (\w+)\(')

#: What a name of C++ starts with where the module's class does not.
PREFIX: str = 'Sk'


def generate(module: str, folder: Path, into: Path) -> set[str]:
    # The stubs as pybind11-stubgen writes them, and the names it did not
    # know.
    environment = dict(os.environ)
    environment['PYTHONPATH'] = os.pathsep.join(
        [str(folder)] + [
            path for path in [environment.get('PYTHONPATH', '')] if path])
    done = subprocess.run(
        [sys.executable, '-m', 'pybind11_stubgen', module, '-o', str(into),
         '--root-suffix=-stubs'],
        env=environment, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit('pybind11-stubgen: {}\n{}'.format(
            done.returncode, done.stderr[-2000:]))
    return set(UNKNOWN.findall(done.stderr))


def without_keyword_members(text: str) -> tuple[str, int]:
    # Each definition named by a word of Python's goes: its decorators, its
    # line and its body.
    lines = text.split('\n')
    kept: list[str] = []
    removed = 0
    index = 0
    while index < len(lines):
        found = DEFINED.match(lines[index])
        if found is None or not keyword.iskeyword(found.group(2)):
            kept.append(lines[index])
            index += 1
            continue
        indent = found.group(1)
        while kept and kept[-1].startswith(indent + '@'):
            kept.pop()
        index += 1
        while index < len(lines) and (
                not lines[index].strip()
                or len(lines[index]) - len(lines[index].lstrip())
                > len(indent)):
            index += 1
        removed += 1
    return '\n'.join(kept), removed


def with_known_names(text: str, unknown: set[str]) -> tuple[str, int]:
    # The names of C++ in the code, never in a docstring, by the classes
    # the file itself defines at its top.
    classes = set(re.findall(r'^class (\w+)', text, re.MULTILINE))
    lines = text.split('\n')
    changes: list[tuple[int, int, int, str]] = []
    after_dot = False
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.NAME and token.string in unknown \
                and not after_dot:
            own = token.string.removeprefix(PREFIX)
            changes.append((
                token.start[0] - 1, token.start[1], token.end[1],
                own if own != token.string and own in classes
                else 'typing.Any'))
        after_dot = token.type == tokenize.OP and token.string == '.'
    for row, start, end, name in reversed(changes):
        lines[row] = lines[row][:start] + name + lines[row][end:]
    fixed = '\n'.join(lines)
    if changes and not re.search(r'^import typing$', fixed, re.MULTILINE):
        fixed = fixed.replace(
            'from __future__ import annotations\n',
            'from __future__ import annotations\nimport typing\n', 1)
    return fixed, len(changes)


def arguments(line: str) -> tuple[int, list[str]] | None:
    # Where the arguments of the definition on a line start, and each of
    # them as it is written.
    found = DEFINED.match(line)
    if found is None:
        return None
    start = found.end()
    parts: list[str] = []
    depth = 0
    part = start
    for index in range(start, len(line)):
        character = line[index]
        if character in '([{':
            depth += 1
        elif character in ')]}':
            if depth == 0:
                parts.append(line[part:index])
                return start, parts
            depth -= 1
        elif character == ',' and depth == 0:
            parts.append(line[part:index])
            part = index + 1
    return None


def has_default(argument: str) -> bool:
    depth = 0
    for character in argument:
        if character in '([{':
            depth += 1
        elif character in ')]}':
            depth -= 1
        elif character == '=' and depth == 0:
            return True
    return False


def with_arguments_in_order(line: str) -> str:
    # The first argument without a default after one with a default, and
    # those after it, are given by name.
    found = arguments(line)
    if found is None:
        return line
    start, parts = found
    defaulted = False
    for index, argument in enumerate(parts):
        if argument.strip().startswith('*'):
            return line
        if has_default(argument):
            defaulted = True
        elif defaulted:
            parts.insert(index, ' *')
            return line[:start] + ','.join(parts) + line[
                start + len(','.join(parts[:index] + parts[index + 1:])):]
    return line


def parsing(text: str, name: str) -> tuple[str, int]:
    # The lines Python does not read are put right one after the other.
    lines = text.split('\n')
    changed = 0
    while True:
        try:
            ast.parse('\n'.join(lines))
        except SyntaxError as error:
            row = (error.lineno or 1) - 1
            fixed = with_arguments_in_order(lines[row])
            if fixed == lines[row]:
                raise SystemExit('{}: line {} does not parse: {}'.format(
                    name, error.lineno, error.text))
            lines[row] = fixed
            changed += 1
        else:
            return '\n'.join(lines), changed


def main() -> None:
    module, folder, into = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    name = module + '-stubs'
    with tempfile.TemporaryDirectory() as scratch:
        unknown = generate(module, folder, Path(scratch))
        files = sorted((Path(scratch) / name).rglob('*.pyi'))
        if not files:
            raise SystemExit('pybind11-stubgen wrote no stubs of ' + module)
        for file in files:
            text, removed = without_keyword_members(file.read_text())
            text, renamed = with_known_names(text, unknown)
            text, ordered = parsing(text, file.name)
            file.write_text(text)
            print('{}/{}: {} lines, {} members left out, {} names of '
                  'C++ replaced, {} definitions with arguments by '
                  'name'.format(
                      name, file.relative_to(Path(scratch) / name),
                      text.count('\n'), removed, renamed, ordered))
        into.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(into / name, ignore_errors=True)
        shutil.copytree(Path(scratch) / name, into / name)


if __name__ == '__main__':
    main()
