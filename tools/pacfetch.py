#!/usr/bin/env python3
"""Download Arch Linux ARM packages, without installing anything."""
import argparse, hashlib, os, re, shutil, subprocess, sys, tarfile
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote, urlsplit

DEFAULT = 'https://cdnmirror.com/archlinuxarm'
DEFAULT_SOURCES = Path('/etc/pacfetch/sources.list')
LOCAL_SOURCES = Path(__file__).resolve().with_name('sources.list')
DEFAULT_SKIP = Path('/data/adb/modules/gnu_android/installed.txt')
DEFAULT_VERSIONS = Path('/usr/var/lib/pacfetch/installed.tsv')

def curl(url, target):
    subprocess.run(['curl','-fL','--retry','3','--connect-timeout','15',
                    '--proto','=https','--proto-redir','=https','-o',str(target),url], check=True)

def normalize_mirror(raw):
    """Accept HTTPS repository bases, before /aarch64."""
    raw = raw.strip().rstrip('/')
    u = urlsplit(raw)
    if (u.scheme != 'https' or not u.hostname or u.username is not None
            or u.password is not None or u.query or u.fragment
            or any(c.isspace() or ord(c) < 32 for c in raw)):
        raise ValueError('Invalid HTTPS mirror base: '+raw)
    # Accept a base ending in /aarch64 too, without duplicating it.
    if raw.endswith('/aarch64'):
        raw = raw[:-len('/aarch64')].rstrip('/')
    return raw


def read_sources(path):
    """Read one mirror base per line; allow blank lines and # comments."""
    mirrors = []
    for lineno, raw in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        try:
            mirror = normalize_mirror(line)
        except ValueError as e:
            raise ValueError(f'{path}:{lineno}: {e}') from e
        if mirror not in mirrors:
            mirrors.append(mirror)
    if not mirrors:
        raise ValueError('No enabled mirrors in '+str(path))
    return mirrors


def configured_mirrors(mirror, sources):
    if mirror is not None:
        return [normalize_mirror(mirror)]
    if sources is not None:
        mirrors = read_sources(sources)
        print(':: Sources:', sources, flush=True)
        return mirrors
    for path in (DEFAULT_SOURCES, LOCAL_SOURCES):
        try:
            mirrors = read_sources(path)
        except FileNotFoundError:
            continue
        print(':: Sources:', path, flush=True)
        return mirrors
    print(f'WARNING: no sources.list found; using {DEFAULT}', file=sys.stderr, flush=True)
    return [DEFAULT]


def check_database(path, repo):
    with tarfile.open(path, 'r:*') as tf:
        if not any(m.isfile() and m.name.endswith('/desc') for m in tf.getmembers()):
            raise ValueError('No package records in '+repo)


def select_mirror(mirrors, repos, out, refresh):
    """Use a single mirror for all repository metadata; isolate caches."""
    for base in mirrors:
        dbdir = out/'.db'/hashlib.sha256(base.encode()).hexdigest()[:16]
        dbdir.mkdir(parents=True, exist_ok=True)
        print(':: Mirror:', base, flush=True)
        pending = []
        try:
            for repo in repos:
                db = dbdir/(repo+'.db')
                if not refresh and db.exists():
                    try:
                        check_database(db, repo)
                        continue
                    except (ValueError, OSError, tarfile.TarError, EOFError):
                        pass
                temp = db.with_suffix('.part')
                temp.unlink(missing_ok=True)
                pending.append((temp, db))
                print(':: Sync', repo, flush=True)
                curl(f'{base}/aarch64/{repo}/{repo}.db', temp)
                check_database(temp, repo)
            # Commit only after all requested repository databases are available.
            for temp, db in pending:
                temp.replace(db)
            return base, dbdir
        except (ValueError, OSError, tarfile.TarError, EOFError, subprocess.CalledProcessError) as e:
            print(f'WARNING: mirror {base} failed: {e}', file=sys.stderr, flush=True)
        finally:
            for temp, _ in pending:
                temp.unlink(missing_ok=True)
    raise ValueError('All configured mirrors failed to supply repository databases')


def fetch_package(mirrors, repo, fn, digest, tmp):
    """Try the metadata mirror first; never accept a mismatched package."""
    for base in mirrors:
        try:
            tmp.unlink(missing_ok=True)
            curl(f'{base}/aarch64/{repo}/{quote(fn, safe="")}', tmp)
            if not valid(tmp, digest):
                raise ValueError('SHA256 mismatch: '+fn)
            return
        except (ValueError, OSError, subprocess.CalledProcessError) as e:
            tmp.unlink(missing_ok=True)
            print(f'WARNING: mirror {base} failed for {fn}: {e}', file=sys.stderr, flush=True)
    raise ValueError('All configured mirrors failed to supply '+fn)


def parse(raw):
    d = defaultdict(list)
    key = None
    for line in raw.decode('utf-8', 'replace').splitlines():
        if re.fullmatch(r'%[A-Z0-9_]+%',line): key = line[1:-1]
        elif not line: key = None
        elif key: d[key].append(line)
    return d

def splitdep(s):
    m = re.fullmatch(r'([^<>=\s]+)(?:(>=|<=|=|>|<)([^\s]+))?',s)
    if not m: raise ValueError('Unsupported dependency: '+s)
    return m.groups()

def read_installed(path):
    """Read plain names, pacman -Q output, or .PKGINFO-style records."""
    names = set()
    for raw in path.read_text(encoding='utf-8-sig').splitlines():
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        if '=' in line:
            key, value = (x.strip() for x in line.split('=', 1))
            if key != 'pkgname':
                continue
            line = value
        name = line.split()[0] if line else ''
        # Also accept package archive filenames, including epochs.
        m = re.fullmatch(r'(.+)-[^-]+-[^-]+-(?:aarch64|any)\.pkg\.tar\.(?:xz|zst|gz)', name)
        if m:
            name = m.group(1)
        if re.fullmatch(r'[A-Za-z0-9@._+\-]+', name):
            names.add(name)
    return names


def read_versions(path):
    result = {}
    if not path.exists(): return result
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line or line == 'name\tversion': continue
        fields = line.split('\t')
        if len(fields) != 2 or not re.fullmatch(r'[A-Za-z0-9@._+\-]+', fields[0]) or not re.fullmatch(r'[^\s]+', fields[1]):
            raise ValueError('Invalid installed version record: '+line)
        if fields[0] in result: raise ValueError('Duplicate installed version: '+fields[0])
        result[fields[0]] = fields[1]
    return result


def hashfile(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def valid(path, digest):
    return path.is_file() and not path.is_symlink() and hashfile(path)==digest

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('packages',nargs='*',help='package names (e.g. git python)')
    ap.add_argument('-o','--output',type=Path,default=Path('/data/local/tmp'),
                    help='download directory (default: /data/local/tmp)')
    source_args=ap.add_mutually_exclusive_group()
    source_args.add_argument('--mirror',help='override sources.list with one HTTPS mirror base')
    source_args.add_argument('--sources','--sources-list',type=Path,
                             help=f'mirror list (default: {DEFAULT_SOURCES}, then sources.list beside script)')
    ap.add_argument('--repos',nargs='+',default=['core','extra','alarm','aur'])
    skip_args=ap.add_mutually_exclusive_group()
    skip_args.add_argument('--skip',type=Path,help=f'installed package list (default: {DEFAULT_SKIP})')
    skip_args.add_argument('--no-skip',action='store_true',help='ignore the installed package list')
    ap.add_argument('--no-deps',action='store_true')
    ap.add_argument('--fetch-optional',action='store_true',
                    help='also fetch optional dependencies of explicitly requested packages and their required dependencies')
    ap.add_argument('--plan',action='store_true',help='show plan only (still downloads repository metadata)')
    ap.add_argument('--refresh','-Sy',action='store_true',
                    help='refresh repository databases; without package names, sync only')
    ap.add_argument('--provider',action='append',default=[],metavar='VIRTUAL=PACKAGE')
    ap.add_argument('--strict-versions',action='store_true',help='require vercmp for nontrivial version constraints')
    ap.add_argument('--versions',type=Path,default=DEFAULT_VERSIONS,help='installed version database')
    ap.add_argument('--upgrade','-Syu',action='store_true',help='refresh and plan upgrades for all installed repository packages')
    ap.add_argument('--reinstall-unknown',action='store_true',help='include legacy installed packages with unknown versions in upgrade')
    ap.add_argument('--allow-version-mismatch',action='store_true',help='without vercmp, fetch unequal versions (may downgrade)')
    a=ap.parse_args()
    if not (a.upgrade or a.packages or a.refresh):
        ap.error('provide package names, --refresh (-Sy), or --upgrade (-Syu)')
    if a.upgrade and (a.packages or a.no_skip or a.no_deps or a.fetch_optional):
        ap.error('--upgrade cannot be combined with package names, --no-skip, --no-deps or --fetch-optional')
    if not a.upgrade and (a.reinstall_unknown or a.allow_version_mismatch):
        ap.error('migration and mismatch options require --upgrade')
    if a.upgrade: a.refresh=True
    if a.no_deps and a.fetch_optional:
        ap.error('--no-deps and --fetch-optional cannot be combined')
    mirrors=configured_mirrors(a.mirror,a.sources)
    if not all(re.fullmatch(r'[a-zA-Z0-9_-]+',r) for r in a.repos): ap.error('invalid repo')
    a.repos=list(dict.fromkeys(a.repos))
    out=a.output.expanduser().resolve(); out.mkdir(parents=True,exist_ok=True)
    if a.refresh and not a.upgrade and not a.packages:
        select_mirror(mirrors,a.repos,out,True)
        print(':: Repository databases refreshed.',flush=True)
        return
    versions=read_versions(a.versions)
    skip=set()
    if a.no_skip:
        print(':: Installed list disabled (--no-skip)',flush=True)
    else:
        if a.skip is not None:
            paths=[a.skip]
        else:
            # Prefer the canonical module list, then common alternative locations.
            paths=[DEFAULT_SKIP, DEFAULT_SKIP.with_name('packages.txt'),
                   Path('/data/local/tmp/installed.txt'), Path.cwd()/'installed.txt']
        loaded=[]
        for skip_path in dict.fromkeys(paths):
            try:
                names=read_installed(skip_path)
            except FileNotFoundError:
                if a.skip is not None: raise
                continue
            skip.update(names)
            loaded.append(skip_path)
            print(f':: Loaded {len(names)} installed package names from {skip_path}',flush=True)
            if a.skip is not None or names:
                break
        if not loaded:
            print(f'WARNING: no installed list found (expected {paths[0]}); no packages skipped',file=sys.stderr,flush=True)
        elif not skip:
            print('WARNING: installed list contains no recognized package names',file=sys.stderr,flush=True)
    if not a.no_skip:
        skip.update(versions)
    if a.upgrade and not skip:
        raise ValueError('No installed package records found')
    choices = {"libcrypt.so": "libxcrypt"}
    choices.update(s.split("=", 1) for s in a.provider)
    records={}; provides=defaultdict(list)
    selected_mirror,dbdir=select_mirror(mirrors,a.repos,out,a.refresh)
    download_mirrors=[selected_mirror]+[m for m in mirrors if m!=selected_mirror]
    for repo in a.repos:
        db=dbdir/(repo+'.db')
        # Support both combined desc records and split desc/depends records.
        # Gather all fields before indexing packages, regardless of tar order.
        entries={}
        with tarfile.open(db,'r:*') as tf:
            for m in tf:
                if not m.isfile(): continue
                parent,sep,kind=m.name.rpartition('/')
                if not sep or kind not in ('desc','depends'): continue
                entry=entries.setdefault(parent,defaultdict(list))
                for key,values in parse(tf.extractfile(m).read()).items():
                    for value in values:
                        if value not in entry[key]: entry[key].append(value)
        count=0; dependency_count=0
        for d in entries.values():
            if not all(d.get(k) for k in ('NAME','VERSION','FILENAME','SHA256SUM','ARCH')): continue
            name=d['NAME'][0]
            if d['ARCH'][0] not in ('aarch64','any') or name in records: continue
            records[name]=(repo,d)
            count+=1
            dependency_count+=bool(d.get('DEPENDS') or d.get('OPTDEPENDS'))
            for p in d.get('PROVIDES',[]):
                pn,op,pv=splitdep(p); provides[pn].append((name,pv if op=='=' else None))
        print(f':: {repo}: {count} packages indexed, {dependency_count} with dependency metadata',flush=True)
        if count and not dependency_count:
            print(f'WARNING: no dependency metadata found in {repo}',file=sys.stderr)
    vercmp=shutil.which('vercmp'); unchecked=set()
    def satisfies(actual,op,expected,dep):
        if not op: return True
        if actual is None: return False
        # SONAME dependencies require an exact ABI match, even without vercmp.
        if op == '=' and splitdep(dep)[0].endswith('.so'):
            return actual == expected
        if actual==expected: n=0
        elif vercmp:
            n=int(subprocess.check_output([vercmp,actual,expected],text=True).strip())
        else:
            if a.strict_versions: raise ValueError('vercmp required for '+dep)
            unchecked.add((dep,actual)); return True
        return {'=':n==0,'>':n>0,'<':n<0,'>=':n>=0,'<=':n<=0}[op]
    def resolve(dep):
        name,op,v=splitdep(dep)
        if name in records and satisfies(records[name][1]['VERSION'][0],op,v,dep): return name
        candidates=sorted({p for p,pv in provides.get(name,[]) if satisfies(pv,op,v,dep)})
        if name in choices:
            if choices[name] in candidates: return choices[name]
            raise ValueError('Invalid provider for '+dep+': '+choices[name])
        selected=[p for p in candidates if p in visited or p in skip]
        if len(selected)==1: return selected[0]
        if len(candidates)==1: return candidates[0]
        if candidates: raise ValueError('Multiple providers for '+dep+': '+', '.join(candidates)+'; use --provider '+name+'=PACKAGE')
        raise ValueError('Unresolved dependency: '+dep)
    visited=set(); order=[]
    def visit(dep):
        name=resolve(dep)
        if name in visited: return
        visited.add(name)
        if not a.no_deps:
            for child in records[name][1].get('DEPENDS',[]): visit(child)
        order.append(name)
    if a.upgrade:
        installed=set(skip)
        wanted=[]
        for name in sorted(installed):
            if name not in records:
                print('FOREIGN '+name+' (not in configured repositories; unchanged)')
                continue
            remote=records[name][1]['VERSION'][0]
            local=versions.get(name)
            if local is None:
                print('UNKNOWN '+name+' -> '+remote)
                if not a.reinstall_unknown: continue
            elif local==remote:
                continue
            elif vercmp:
                cmp=int(subprocess.check_output([vercmp,remote,local],text=True).strip())
                if cmp<=0:
                    if cmp<0: print('AHEAD '+name+' '+local+' (repo '+remote+')')
                    continue
            elif not a.allow_version_mismatch:
                raise ValueError('vercmp required to compare '+name+'; alternatively --allow-version-mismatch (may downgrade)')
            else:
                print('WARNING: version order unknown: '+name+' '+local+' -> '+remote,file=sys.stderr)
            wanted.append(name)
        a.packages=wanted
        if not wanted:
            print(':: No selected upgrades; UNKNOWN entries need --reinstall-unknown.')
            return
    roots=[]
    for dep in a.packages:
        visit(dep)
        name=resolve(dep)
        if name not in roots: roots.append(name)
        if not a.no_deps and not any(records[name][1].get(k) for k in ('DEPENDS','OPTDEPENDS')):
            print(f'WARNING: {name} has no dependency metadata in the repository record; verify if unexpected.',file=sys.stderr)
    if a.fetch_optional:
        for name in roots:
            for entry in records[name][1].get('OPTDEPENDS',[]):
                # Descriptions follow ': '; do not split version epochs (e.g. >=1:2.0).
                dep=entry.split(': ',1)[0].strip()
                try:
                    optional=resolve(dep)
                except ValueError as e:
                    print(f'WARNING: optional dependency of {name} skipped: {e}',file=sys.stderr)
                    continue
                if optional not in visited:
                    print(f':: Optional {name}: {optional}',flush=True)
                    visit(dep)
    if a.upgrade:
        # Resolve dependencies using repository metadata. A selected dependency
        # must also be upgraded if its installed version differs; do not silently
        # accept an unknown/locally newer version as satisfying repo constraints.
        for name in order:
            if name not in installed: continue
            local=versions.get(name)
            remote=records[name][1]['VERSION'][0]
            if local == remote: continue
            if local is None:
                if not a.reinstall_unknown:
                    raise ValueError('Unknown installed dependency '+name+'; use --reinstall-unknown after review')
            elif vercmp:
                cmp=int(subprocess.check_output([vercmp,remote,local],text=True).strip())
                if cmp<0: raise ValueError('Dependency '+name+' is newer locally; refusing downgrade')
                if cmp==0: continue
            elif not a.allow_version_mismatch:
                raise ValueError('vercmp required for dependency '+name)
            skip.discard(name)
    plan=[]
    for name in order:
        repo,d=records[name]; fn=d['FILENAME'][0]; digest=d['SHA256SUM'][0]
        if Path(fn).name!=fn or fn in ('.','..') or not re.fullmatch(r'[0-9a-fA-F]{64}',digest): raise ValueError('Invalid package metadata: '+name)
        plan.append((name,repo,fn,digest.lower(),d['VERSION'][0]))
        print(('SKIP ' if name in skip else 'GET  ')+name+' '+((versions[name]+' -> ') if a.upgrade and name in versions and name not in skip else '')+d['VERSION'][0])
    for dep,actual in sorted(unchecked): print(f'WARNING: version not checked: {dep} (candidate {actual})',file=sys.stderr)
    skipped=sum(n in skip for n,*_ in plan)
    print(f':: {len(plan)} packages, {skipped} skipped (installed), {len(plan)-skipped} to fetch/check',flush=True)
    if skip and not skipped and not a.upgrade:
        print('WARNING: none of the installed package names matched this dependency plan',file=sys.stderr,flush=True)
    if a.plan: return
    if a.upgrade and unchecked:
        raise ValueError('Unverified dependency version constraints; install vercmp before downloading')
    for name,repo,fn,digest,version in plan:
        if name in skip: continue
        dest=out/fn
        if valid(dest,digest): print(':: Cached',fn,flush=True); continue
        tmp=out/(fn+'.part')
        print(':: Download',fn,flush=True)
        fetch_package(download_mirrors,repo,fn,digest,tmp)
        tmp.replace(dest)
    manifest=out/'packages.tsv'
    old={}
    if manifest.exists():
        for line in manifest.read_text().splitlines()[1:]:
            fields=line.split('\t')
            if len(fields)==5: old[fields[2]]=fields
    for name,repo,fn,digest,version in plan:
        if name not in skip: old[fn]=[name,version,fn,repo,digest]
    temp=out/'packages.tsv.part'
    temp.write_text('name\tversion\tfilename\trepo\tsha256\n'+''.join('\t'.join(v)+'\n' for v in old.values()))
    temp.replace(manifest)
    print(':: Done. Files in',out)
    print(':: SHA256 checked against mirror metadata; OpenPGP signatures NOT verified.')

if __name__=='__main__':
    try: main()
    except (ValueError,OSError,tarfile.TarError,EOFError,subprocess.CalledProcessError) as e:
        print('ERROR:',e,file=sys.stderr); sys.exit(1)
