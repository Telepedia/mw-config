#!/usr/bin/env python3
"""Pulls all of our MediaWiki extensions and skins from the extensions.yaml file into the image

If a specific commit is needed, pass commit: in extensions.yaml otherwise, branch: will be used.
"""
import concurrent.futures
import hashlib
import os
import re
import shutil
import subprocess
import sys
import yaml

MW_DIR = os.environ.get('MW_DIR', '/srv/mediawiki')
CACHE_DIR = os.environ.get('MW_FETCH_CACHE') or None
WORKERS = int(os.environ.get('MW_FETCH_WORKERS', '12'))
COMPOSER_WORKERS = int(os.environ.get('MW_FETCH_COMPOSER_WORKERS', '4'))

SHA_RE = re.compile(r'^[0-9a-f]{40}$')

COMPOSER_CMD = [
    'composer', 'install', '--no-dev', '--no-interaction',
    '--prefer-dist', '--ignore-platform-reqs',
]


def run(cmd, cwd=None):
    """Run a command, raising with its output attached so a failure names the extension."""
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            '%s exited %d\n%s%s' % (' '.join(cmd), proc.returncode, proc.stdout, proc.stderr)
        )
    return proc.stdout


def mirror_for(repo):
    """A stable cache path per repository URL."""
    digest = hashlib.sha256(repo.encode()).hexdigest()[:16]
    return os.path.join(CACHE_DIR, digest + '.git')


def ensure_mirror(repo):
    mirror = mirror_for(repo)
    if not os.path.isdir(os.path.join(mirror, 'objects')):
        os.makedirs(mirror, exist_ok=True)
        run(['git', 'init', '-q', '--bare', mirror])
    remotes = run(['git', '-C', mirror, 'remote']).split()
    if 'origin' in remotes:
        run(['git', '-C', mirror, 'remote', 'set-url', 'origin', repo])
    else:
        run(['git', '-C', mirror, 'remote', 'add', 'origin', repo])
    return mirror


def export(mirror, ref, path):
    """Write a clean tree with no .git"""
    tar = path.rstrip('/') + '.tar'
    os.makedirs(path, exist_ok=True)
    try:
        run(['git', '-C', mirror, 'archive', '--format=tar', '-o', tar, ref])
        run(['tar', '-xf', tar, '-C', path])
    finally:
        if os.path.exists(tar):
            os.unlink(tar)


def have_commit(mirror, commit):
    return subprocess.run(
        ['git', '-C', mirror, 'cat-file', '-e', commit + '^{commit}'],
        capture_output=True,
    ).returncode == 0


def fetch(name, d):
    path = os.path.join(MW_DIR, d['path'])
    repo = d['repo_url']
    branch = d.get('branch', 'master')
    commit = d.get('commit')

    # a malformed pin must not quietly degrade into tracking the branch
    if commit is not None and not SHA_RE.match(str(commit)):
        raise RuntimeError('commit is not a 40-character sha: %r' % (commit,))

    if os.path.isdir(path) and not os.path.isdir(os.path.join(path, '.git')):
        shutil.rmtree(path)
    if os.path.exists(path):
        return 'skipped'

    # git archive does not carry submodules, so those still need a working clone
    if not CACHE_DIR or d.get('shallow_submodules'):
        if commit:
            os.makedirs(path, exist_ok=True)
            run(['git', 'init', '-q', path])
            run(['git', '-C', path, 'remote', 'add', 'origin', repo])
            run(['git', '-C', path, 'fetch', '-q', '--depth', '1', 'origin', commit])
            run(['git', '-C', path, 'checkout', '-q', 'FETCH_HEAD'])
        else:
            run(['git', 'clone', '-q', '--depth', '1', '--branch', branch, repo, path])
        if d.get('shallow_submodules'):
            run(['git', '-C', path, 'submodule', 'update', '--init', '--recursive'])
        shutil.rmtree(os.path.join(path, '.git'), ignore_errors=True)
        return 'cloned'

    mirror = ensure_mirror(repo)
    if commit:
        cached = have_commit(mirror, commit)
        if not cached:
            run(['git', '-C', mirror, 'fetch', '-q', '--depth', '1', 'origin', commit])
        export(mirror, commit, path)
        return 'cached' if cached else 'fetched'

    run(['git', '-C', mirror, 'fetch', '-q', '--depth', '1', 'origin',
         '+refs/heads/%s:refs/heads/%s' % (branch, branch)])
    export(mirror, 'refs/heads/' + branch, path)
    return 'fetched (unpinned)'


def main():
    with open('extensions.yaml') as f:
        manifest = yaml.safe_load(f)

    outcomes = {}
    failures = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(fetch, n, d): n for n, d in manifest.items()}
        for future in concurrent.futures.as_completed(futures):
            name = futures[future]
            try:
                outcomes[future.result()] = outcomes.get(future.result(), 0) + 1
            except Exception as exc:
                failures.append((name, exc))

    if not failures:
        needs_composer = [(n, d) for n, d in manifest.items() if d.get('composer')]
        with concurrent.futures.ThreadPoolExecutor(max_workers=COMPOSER_WORKERS) as pool:
            futures = {
                pool.submit(run, COMPOSER_CMD, os.path.join(MW_DIR, d['path'])): n
                for n, d in needs_composer
            }
            for future in concurrent.futures.as_completed(futures):
                name = futures[future]
                try:
                    future.result()
                except Exception as exc:
                    failures.append((name, exc))

    for name, exc in failures:
        print('FAILED %s: %s' % (name, exc), file=sys.stderr)
    if failures:
        sys.exit(1)

    summary = ', '.join('%d %s' % (v, k) for k, v in sorted(outcomes.items()))
    print('Fetched %d extensions/skins into %s (%s)' % (len(manifest), MW_DIR, summary))


if __name__ == '__main__':
    main()
