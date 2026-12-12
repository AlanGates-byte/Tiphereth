# install.sh

A lightweight package installer for the **GNU/Android Framework**, designed to work alongside [Arch Linux ARM](https://archlinuxarm.org/) packages downloaded by `pacfetch.py`.

**One tool to fetch. One tool to install. No libalpm.**

## Features

- Batch extraction of `.pkg.tar.xz` package archives.
- Directory merging and replacement of existing files using GNU `cp`.
- Preservation of symbolic links and Unix file permissions.
- Direct recording of successfully installed package names in `installed.txt`.
- Cleanup of downloaded archives and temporary extraction files after installation.
- No package installation hooks, daemon, or complex local database.

## Requirements

- A working, rooted GNU/Android environment with the module ID `gnu_android`.
- GNU `tar` at `/usr/bin/tar`, with XZ decompression support.
- GNU `cp` at `/usr/bin/cp` (including `--remove-destination`).
- Standard shell utilities and sufficient free space for the archives, extracted files and installed payload.
- Trusted, compatible Arch Linux ARM `aarch64` or `any` package archives.

`pacfetch.py` is recommended for downloading packages and resolving dependencies, but is not required if the archives have already been obtained.

## Usage

Enter GNU/Android from a root shell:

```sh
unset ENV BASH_ENV
/data/adb/modules/gnu_android/gnu-shell
```

Download the required packages, for example:

```sh
cd /data/local/tmp
python3 pacfetch.py git
```

Review the selected packages and verify their authenticity before installing. Back up the module and make sure the staging directory is clean and contains no mounts.
You may run ”mkdir /data/local/tmp/gnu-rootfs” before your first run.

Run the installer from the directory containing the downloaded archives:

```sh
cd /data/local/tmp
/system/bin/sh ./install.sh
```

The installer operates on **all matching `.pkg.tar.xz` archives** in the current directory, not just the most recent download. Keep unrelated archives elsewhere. The cleanup step is intended for the default download directory, `/data/local/tmp`.

## Directory layout

| Purpose | Path |
| --- | --- |
| Download directory | `/data/local/tmp/` |
| Extraction staging directory | `/data/local/tmp/gnu-rootfs/` |
| GNU/Android module | `/data/adb/modules/gnu_android/` |
| Installed package list | `/data/adb/modules/gnu_android/installed.txt` |

Package payloads are merged as follows:

| Package directory | Module directory | Runtime path |
| --- | --- | --- |
| `usr/` | `usr/` | `/usr` |
| `etc/` | `etc/` | `/etc` |
| `var/` | `usr/var/` | `/var` |

The runtime mappings rely on the GNU/Android Framework. The installer is not a general-purpose root filesystem installer and does not install arbitrary top-level package directories.

Existing directories are merged rather than replaced wholesale. Files with the same name may be overwritten; unrelated existing files are retained. Symbolic links are copied as links, rather than dereferenced. File/directory type conflicts may still cause errors.

Package metadata such as `.PKGINFO`, `.BUILDINFO`, `.MTREE` and `.INSTALL` is excluded from the extracted payload. Package names are read from `.PKGINFO` inside each archive for the installation record.

## Installed package list

The installer is intended to append package names directly to:

```text
/data/adb/modules/gnu_android/installed.txt
```

Example:

```text
coreutils
gcc
git
python
```

One package name per line. Duplicate entries are harmless: `pacfetch.py` reads the list into a set and skips matching package names by default. No separate `packages.txt` or version database is needed.

This list is not a file ownership database and does not verify installed versions or the presence of individual files. Use `pacfetch.py --no-skip PACKAGE` if packages need to be fetched again.

## Limitations and safety

- This installer requires root and writes directly into the GNU/Android module. Only install packages from trusted sources. `pacfetch.py` checks SHA-256 hashes against mirror metadata but does not verify OpenPGP signatures.
- No dependency resolution or signature verification is performed by the installer itself.
- No automatic uninstall, file ownership tracking, conflict resolution, transaction rollback or complete upgrade mechanism.
- Do not blindly overwrite live runtime libraries (especially glibc or the dynamic linker). Use a separate maintenance environment or prepare an offline module copy for such upgrades.
- Arch Linux ARM installation scripts and transaction hooks are not executed. Some packages need manual setup, such as generating CA certificate bundles or adjusting paths and configuration.
- This workflow assumes compatible package versions and ABI. Do not mix incompatible distributions or library versions.
- Cleanup deletes staging files and downloaded archives. Make sure the staging directory is dedicated to this task, is not a symbolic link and contains no mounted filesystems. Preserve archives elsewhere if needed.
- Installation is not atomic. A failed copy may leave a partially updated module. The intended workflow records packages and performs cleanup only after successful extraction and copying.

## Design philosophy

`pacfetch.py` resolves dependencies and downloads packages. `install.sh` extracts and installs them. `installed.txt` is the shared package list.

No unnecessary abstraction. No libalpm. Just shell scripts, package archives and GNU utilities.

## Credits

Package archives are provided by [Arch Linux ARM](https://archlinuxarm.org/). This project is independent of Arch Linux ARM and Pacman. Third-party packages retain their original licenses.

---

**Fetch separately. Install simply. Keep it KISS.**
