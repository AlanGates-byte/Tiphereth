# pacfetch

A lightweight, download-only package fetcher for **Arch Linux ARM (AArch64)**, designed for the GNU/Android Framework.

Think of it as Pacman Lite: resolve dependencies, download packages, and leave installation to the user.

**Keep It Simple. No libalpm. No installation hooks.**

## Features

- Supports the `core`, `extra`, `alarm` and `aur` repositories.
- Resolves required dependencies recursively and optional dependencies on request.
- Supports virtual packages, providers and exact SONAME ABI matching.
- Skips packages listed in `installed.txt` and reuses valid cached downloads.
- Checks package SHA-256 hashes against repository metadata.
- Caches repository databases and records downloads in `packages.tsv`.
- Does not install, upgrade or remove any system packages.

## Requirements

- Python 3.8 or newer (with standard-library archive support for the repository databases).
- `curl` available in `PATH`, with a working CA certificate bundle.
- Write access to the download directory.
- `vercmp` (optional, required for strict nontrivial version checks).

No third-party Python packages or libalpm are required. Root is not intrinsically required, but GNU/Android's default paths may require root access.

## Usage

Save the script as `pacfetch.py`, then run:

```sh
python3 pacfetch.py git
python3 pacfetch.py python --fetch-optional
python3 pacfetch.py git python make
```

Use an alternative Arch Linux ARM HTTPS mirror:

```sh
python3 pacfetch.py git \
    --mirror https://mirrors.ustc.edu.cn/archlinuxarm \
    --fetch-optional
```

Preview dependencies without downloading package archives:

```sh
python3 pacfetch.py python --fetch-optional --plan
```

`--plan` may still download repository metadata.

## Options

| Option | Description |
| --- | --- |
| `-o PATH`, `--output PATH` | Download directory (default: `/data/local/tmp`) |
| `--mirror URL` | HTTPS mirror base, without `/aarch64` (default: `https://cdnmirror.com/archlinuxarm`) |
| `--repos REPO ...` | Repositories to search, in priority order |
| `--skip FILE` | Read a custom installed-package list |
| `--no-skip` | Ignore installed-package records |
| `--no-deps` | Download only explicitly requested packages |
| `--fetch-optional` | Include optional dependencies of explicitly requested packages and their required dependencies |
| `--plan` | Display the download plan only |
| `--refresh` | Refresh cached repository databases |
| `--provider VIRTUAL=PACKAGE` | Select a provider for a virtual dependency; repeat as needed |
| `--strict-versions` | Require `vercmp` for nontrivial version comparisons |
| `-h`, `--help` | Show command-line help |

`--no-deps` and `--fetch-optional` cannot be combined. Optional dependencies are not recursively expanded into further optional dependencies.

## Installed package list

By default, pacfetch looks for an installed-package list in this order:

1. `/data/adb/modules/gnu_android/installed.txt`
2. `/data/adb/modules/gnu_android/packages.txt`
3. `/data/local/tmp/installed.txt`
4. `./installed.txt`

The first list containing recognized package names is used. The recommended format is one package name per line:

```text
glibc
coreutils
gcc
curl
```

Duplicate entries are harmless. The parser also accepts `pkgname = NAME` records, `NAME VERSION` lines and supported package archive filenames.

Installed names are skipped during downloading, but their repository dependencies are still resolved. This list does **not** verify installed versions or files. Keep it up to date after installation or removal.

## GNU/Android workflow

1. Download packages using pacfetch.
2. Review the selected packages and any warnings.
3. Verify package authenticity before installation.
4. Extract and merge packages into the GNU/Android module using a separate installer or manual commands.
5. Record successfully installed package names in `installed.txt`.

The default output directory contains package archives, `.db/` (repository cache) and `packages.tsv` (download manifest). A separate installer can consume these archives; pacfetch itself never installs them.

## Limitations and security

- Only Arch Linux ARM `aarch64` and `any` packages are indexed.
- HTTPS is required. SHA-256 checks use hashes supplied by the mirror; OpenPGP signatures are **not verified**. This is not a substitute for independent package authenticity verification.
- Without `vercmp`, nontrivial ordinary version constraints may be accepted with a warning. Exact SONAME ABI constraints are still checked.
- This is not a complete package manager: no transaction handling, conflict detection, rollback, removal, or installation hooks.
- Cached metadata and installed-package records may be stale. Use `--refresh` and review dependency versions when appropriate. Do not blindly overwrite live runtime libraries.

## Credits

Package archives and repository metadata are provided by [Arch Linux ARM](https://archlinuxarm.org/). This project is independent of Arch Linux ARM and Pacman. Third-party packages retain their respective licenses.

---

**Download what you need. Install it your way.**
