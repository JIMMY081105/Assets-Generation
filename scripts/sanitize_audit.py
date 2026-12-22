#!/usr/bin/env python3
"""Fail-closed publication audit: worktree, index blobs, diffs and Git config.

Private policy literals are assembled from fragments so this policy file itself
contains none of the prohibited identifiers. Findings disclose rule and location,
never the matched value. No files are modified. No external dependencies.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import zlib

MAX_FILE_BYTES = 5_000_000
MAX_REPO_BYTES = 20_000_000


def policy():
    private_words = [
        ('sun', 'ming', 'yuan'), ('para', 'cloud'), ('s', 'q', 'z'),
        ('k8', 's2'), ('id', 'cc1'), ('id', 'cc2'), ('yi', 'xing'),
        ('ma', 'yi', 'xing'), ('ming', 'yuan'), ('sc', 'vj260'), ('hf', 'yym4'),
        ('notting', 'ham'), ('Zhao', 'Zerui'), ('Phron', '-Labs'),
        ('Mime', 'sis'), ('Hap', 'he'), ('Hands', 'On'), ('tsing', 'hua'),
        ('RCS', '_R4'), ('para', 'cloud_', 'ed25519'), ('id_', 'ed25519'),
    ]
    rules = [('private_identifier', '|'.join(re.escape(''.join(x)) for x in private_words), re.I)]
    rules += [
        ('private_network', r'(?<![\d.])(?:10[.](?:210|220)|82[.]221|192[.]168)[.]', 0),
        ('private_port', r'(?<!\d)(?:' + '|'.join(a+b for a,b in [('322','01'),('304','26'),('311','89'),('293','16')]) + r')(?!\d)', 0),
        ('drive_path', r'(?<![A-Za-z0-9])[A-Za-z]:[\\/]', 0),
        ('private_posix_path', r'/(?:' + '|'.join(['ceph'+'fs/shared', 'local'+'ssd', 'root/'+'ming'+'yuan']) + r')(?:[/\\]|\b)', re.I),
        ('home_directory', r'/(?:home|Users)/[^\s/]+|[Cc]:[\\/]+Users[\\/]+[^\s\\/]+', 0),
        ('secret_prefix', '|'.join(re.escape(a+b) for a,b in [('gh','o_'),('s','k-'),('h','f_')]), 0),
        ('private_key', 'PRIVATE' + r'\s+' + 'KEY', re.I),
        ('email', r'\b[A-Za-z0-9.!#$%&\x27*+/=?^_`{|}~-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}\b', 0),
        ('credential_assignment', r'(?i)(?:api[_-]?key|password|access[_-]?token|client[_-]?secret)\s*[:=]\s*[\x22\x27][A-Za-z0-9_+/.=-]{12,}[\x22\x27]', 0),
    ]
    return [(name, re.compile(pattern, flags)) for name, pattern, flags in rules]


def audit(root):
    findings = []
    patterns = policy()
    checked = {'worktree_files': 0, 'index_blobs': 0, 'diffs': 0, 'history_blobs': 0}

    def hit(location, rule, line=0):
        findings.append({'location': location, 'line': line, 'rule': rule})

    def scan(location, data):
        # Scan image metadata, not compressed pixel entropy (which can randomly
        # resemble short policy strings). Other file types are never exempted.
        if data.startswith(b'\xff\xd8'):
            chunks = []
            pos = 2
            while pos < len(data):
                pos = data.find(b'\xff', pos)
                if pos < 0: raise ValueError('Malformed JPEG')
                while pos < len(data) and data[pos] == 255: pos += 1
                if pos >= len(data): raise ValueError('Truncated JPEG')
                marker = data[pos]; pos += 1
                if marker == 217:
                    chunks.append(data[pos:]); break
                if marker == 0 or 208 <= marker <= 215: continue
                length = int.from_bytes(data[pos:pos+2], 'big')
                if length < 2 or pos+length > len(data): raise ValueError('Invalid JPEG segment')
                if 224 <= marker <= 239 or marker == 254:
                    chunks.append(data[pos+2:pos+length])
                pos += length
            data = b'\n'.join(chunks)
        elif data.startswith(b'\x89PNG\r\n\x1a\n'):
            chunks=[]; pos=8
            while pos < len(data):
                length=int.from_bytes(data[pos:pos+4],'big'); kind=data[pos+4:pos+8]
                payload=data[pos+8:pos+8+length]
                if len(payload)!=length: raise ValueError('Invalid PNG chunk')
                if kind in (b'tEXt',b'eXIf'): chunks.append(payload)
                if kind==b'iTXt':
                    key,tail=payload.split(b'\0',1)
                    flag,method=tail[:2]
                    language,translated,body=tail[2:].split(b'\0',2)
                    if flag not in (0,1) or method!=0: raise ValueError('Invalid PNG text encoding')
                    chunks.extend([key,language,translated,zlib.decompress(body) if flag else body])
                if kind==b'zTXt':
                    key,compressed=payload.split(b'\0',1)
                    chunks.extend([key,zlib.decompress(compressed[1:])])
                pos += 12+length
                if kind==b'IEND':
                    chunks.append(data[pos:]); break
            data=b'\n'.join(chunks)
        # Check byte-oriented and Unicode text, including binary metadata.
        texts = {data.decode('latin-1')}
        for encoding in ('utf-8-sig', 'utf-16', 'utf-16-le', 'utf-16-be', 'utf-32'):
            try:
                texts.add(data.decode(encoding))
            except (UnicodeError, LookupError):
                pass
        seen = set()
        for text in texts:
            # Also expose JSON-escaped separators and Unicode escapes.
            variants = [text, text.replace('\\/', '/').replace('\\\\', '\\')]
            variants.append(re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m[1], 16)), variants[-1]))
            for value in variants:
                for rule, pattern in patterns:
                    for match in pattern.finditer(value):
                        line = value.count('\n', 0, match.start()) + 1
                        if (rule, line) not in seen:
                            hit(location, rule, line)
                            seen.add((rule, line))

    def git(*args):
        proc = subprocess.run(['git', '-C', str(root), *args], capture_output=True)
        if proc.returncode:
            raise RuntimeError('Git inventory or diff could not be read')
        return proc.stdout

    total = 0
    for folder, dirs, files in os.walk(root, followlinks=False):
        parent = Path(folder)
        in_git = '.git' in parent.relative_to(root).parts
        for name in list(dirs):
            p = parent / name
            if p.is_symlink() or (hasattr(p, 'is_junction') and p.is_junction()):
                hit(p.relative_to(root).as_posix(), 'symlink_or_junction')
                dirs.remove(name)
            if name == '__pycache__':
                hit(p.relative_to(root).as_posix(), 'bytecode_directory')
        for name in files:
            p = parent / name
            rel = p.relative_to(root).as_posix()
            if p.is_symlink():
                hit(rel, 'symlink'); continue
            size = p.stat().st_size
            total += size
            if size > MAX_FILE_BYTES:
                hit(rel, 'file_over_5_MB')
            if name.endswith(('.pyc', '.pyo')):
                hit(rel, 'bytecode_file')
            if not in_git:
                scan(rel + ':name', rel.encode())
                scan(rel, p.read_bytes())
                checked['worktree_files'] += 1
    if total >= MAX_REPO_BYTES:
        hit('.', 'repository_at_least_20_MB')
    if not (root / '.git').is_dir():
        raise RuntimeError('A standalone Git clone is required')
    scan('git-local-config', git('config', '--local', '--list'))
    for entry in git('ls-files', '--stage', '-z').split(b'\0'):
        if not entry: continue
        meta, name = entry.split(b'\t', 1)
        mode, oid, stage = meta.split()
        rel = name.decode('utf-8', errors='replace')
        scan('index-name', name)
        if mode not in (b'100644', b'100755') or stage != b'0':
            hit('index:' + rel, 'unsupported_index_entry'); continue
        data = git('cat-file', 'blob', oid.decode())
        if len(data) > MAX_FILE_BYTES: hit('index:' + rel, 'file_over_5_MB')
        if '__pycache__' in rel.split('/') or rel.endswith(('.pyc', '.pyo')):
            hit('index:' + rel, 'bytecode_entry')
        scan('index:' + rel, data)
        checked['index_blobs'] += 1
    for args in (('--cached',), ()):
        scan('staged-diff' if args else 'unstaged-diff', git('diff', *args, '--no-ext-diff', '--no-textconv', '--unified=3'))
        checked['diffs'] += 1
    # Prior committed blobs must be clean too; a deletion cannot hide history.
    for line in git('rev-list', '--objects', '--all').splitlines():
        oid, _, name = line.partition(b' ')
        if git('cat-file', '-t', oid.decode()).strip() != b'blob': continue
        data = git('cat-file', 'blob', oid.decode())
        rel = name.decode('utf-8', errors='replace')
        if len(data) > MAX_FILE_BYTES: hit('history:' + rel, 'file_over_5_MB')
        scan('history:' + rel, data)
        checked['history_blobs'] += 1
    return {'hits': len(findings), 'findings': findings, 'checked': checked,
            'total_bytes_including_git': total, 'status': 'PASS' if not findings else 'FAIL',
            'limitations': 'Regex policy cannot prove absence of arbitrary unknown secrets or text rendered in image pixels; figures require visual review.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('.'))
    parser.add_argument('--fail-on-hit', action='store_true')
    args = parser.parse_args()
    try:
        result = audit(args.root.resolve())
    except (OSError, RuntimeError, ValueError) as exc:
        print(json.dumps({'status': 'ERROR', 'error_type': type(exc).__name__}))
        return 2
    print(json.dumps(result, indent=2))
    return 1 if result['hits'] and args.fail_on_hit else 0


if __name__ == '__main__':
    sys.exit(main())
