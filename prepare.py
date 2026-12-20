"""Rebuild the pinned FDULang tree without copying the upstream repository into Git."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
META = json.loads((ROOT / 'baseline/provenance.json').read_text(encoding='utf-8'))
UPSTREAM = 'https://github.com/SetsunaChyan/fdupa-lab-2026.git'
REV = 'c152d976246c949ab971073d4fdf168d60faf019'
TARGET = ROOT / 'vendor/fdulang'
LABS = {'src/labs/' + name + '.cpp' for name in
        ('lab1_interval', 'lab2_octagon', 'lab3_context')}


def apply_delta(data, patch):
    """Apply diff -n edits. All positions refer to the unmodified file."""
    source = data.splitlines(keepends=True)
    delta = iter(patch.read_bytes().splitlines(keepends=True))
    out, cursor = [], 0
    for op in delta:
        match = re.fullmatch(rb'([ad])(\d+) ([1-9]\d*)\n', op)
        if not match:
            raise ValueError(f'Invalid delta in {patch.name}')
        action, pos, count = match.groups()
        count = int(count)
        start = int(pos) - (action == b'd')
        if not cursor <= start <= len(source):
            raise ValueError(f'Invalid offset in {patch.name}')
        out.extend(source[cursor:start])
        cursor = start
        if action == b'd':
            cursor += count
            if cursor > len(source):
                raise ValueError(f'Deletion past EOF in {patch.name}')
        else:
            for _ in range(count):
                line = next(delta, None)
                if line is None:
                    raise ValueError(f'Truncated delta in {patch.name}')
                out.append(line)
    return b''.join(out + source[cursor:])


def validate(folder):
    paths = set()
    for f in folder.rglob('*'):
        if f.is_symlink():
            raise ValueError(f'Unexpected symlink under {folder}')
        if f.is_file():
            paths.add(f.relative_to(folder).as_posix())
    if paths != set(META['files']):
        raise ValueError('Source inventory does not match the 115 pinned files.')
    for path, digest in META['files'].items():
        if hashlib.sha256((folder / path).read_bytes()).hexdigest() != digest:
            raise ValueError('FDULang source mismatch: ' + path)


def materialize(repo, output):
    # Only the commit object is read. The user's working tree is never checked out.
    archive = subprocess.check_output(
        ['git', '-C', str(repo), 'archive', '--format=tar', REV],
        env=dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_ALLOW_PROTOCOL='file'))
    with tarfile.open(fileobj=io.BytesIO(archive), mode='r:') as tar:
        for member in tar:
            if member.isdir():
                continue
            name = member.name
            if (not member.isfile() or name not in META['files']
                    or Path(name).is_absolute() or '..' in Path(name).parts):
                raise ValueError('Unexpected file in upstream commit')
            content = tar.extractfile(member).read()
            path = output / name
            if name in LABS:
                content = apply_delta(content, ROOT / 'labs' / (path.name + '.diff'))
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as f:
                f.write(content)
    validate(output)


def ensure_sources(fetch=False):
    if sys.version_info < (3, 9):
        raise ValueError('Python 3.9+ is required.')
    if META['base_commit'] != REV or META['origin'] != UPSTREAM:
        raise ValueError('Unexpected upstream revision or URL.')
    if TARGET.is_symlink() or TARGET.parent.is_symlink():
        raise ValueError('Refusing a symlinked vendor directory.')
    if TARGET.exists():
        validate(TARGET)
        return
    override = os.environ.get('FDULANG_REPO')
    if not fetch:
        candidates = ([Path(override).expanduser()] if override else
                      [p / 'fdupa-lab-2026' for p in (ROOT, ROOT.parent, ROOT.parent.parent)])
        source = next((p for p in candidates if (p / '.git').exists()), None)
        if source is None:
            raise ValueError('Set FDULANG_REPO to a local fdupa-lab-2026 Git checkout '
                             'or explicitly run python3 -B prepare.py --fetch.')
    TARGET.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=TARGET.parent) as d:
        if fetch:
            source = Path(d) / 'upstream'
            subprocess.run(['git', '-c', 'credential.helper=', 'clone', '--bare',
                            '--no-tags', UPSTREAM, str(source)], check=True,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT='0', GIT_ALLOW_PROTOCOL='https'))
        tree = Path(d) / 'tree'
        materialize(source, tree)
        if TARGET.exists() or TARGET.is_symlink():
            raise ValueError('Another process prepared the tree. Please retry.')
        tree.rename(TARGET)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch', action='store_true',
                        help='Fetch only the public course repository if sources are missing.')
    try:
        ensure_sources(parser.parse_args().fetch)
    except (ValueError, OSError, subprocess.CalledProcessError, tarfile.TarError) as err:
        sys.exit(str(err))
    print('Verified all 115 FDULang files against the experiment archive.')
