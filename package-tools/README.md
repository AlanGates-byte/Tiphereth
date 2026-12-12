# GNU/Android package tools — upgrade preview

Based on the supplied pacfetch.py and install.sh. Download and installation remain separate.

* `pacfetch --upgrade --plan` refreshes repository metadata and displays the selected upgrades without downloading package payloads.
* `pacfetch --upgrade` downloads selected upgrades and their repository dependencies into `/data/local/tmp`.
* `pacfetch --upgrade --reinstall-unknown --plan` includes packages from the legacy name-only list whose installed version is unknown. It cannot infer an old version from the current repository. Review the plan before removing `--plan`.
* An external Arch-compatible `vercmp` is needed for ordered comparisons of unequal versions and nontrivial dependency constraints. It is not bundled. `--allow-version-mismatch` explicitly permits fetching unequal versions without knowing their order (potential downgrades); it does not bypass the upgrade download guard for unchecked dependency constraints.
* Package names absent from configured repositories are reported as FOREIGN; no automatic replacement or removal is attempted.

Installation: run `install.sh` with explicitly selected archive paths, or without arguments to process all XZ/ZST archives in `/data/local/tmp`. Duplicate package names in one batch are refused. Archives remain on disk by default; `GNU_ANDROID_CLEAN=1` removes only the selected archives after successful copying and recording. Review/verify archives before root installation. SHA256 from mirror metadata is not independent signature verification.

The installed version file is `/usr/var/lib/pacfetch/installed.tsv` (module backing path `/data/adb/modules/gnu_android/usr/var/lib/pacfetch/installed.tsv`). The existing module `installed.txt` is retained. The installer maps `usr/`, `etc/`, `var/` onto module `usr/`, `etc/`, `usr/var/` respectively; it refuses payloads targeting `usr/home` or its version database. The private extraction directory is inside the module, not the publicly writable download directory.

Before upgrading, back up the module and use an offline maintenance environment for runtime libraries. For Termux outside GNU/Android, with GNU tar, coreutils, sed, awk, xz, zstd installed:

```
GNU_ANDROID_TOOLBIN=/data/data/com.termux/files/usr/bin /system/bin/sh /path/to/install.sh /data/local/tmp/example.pkg.tar.zst
```

The installer refuses several named core packages when using the default GNU tools or when the session marker exists. This is a guard, not proof that there are no live GNU processes. Stop all GNU/Android processes before offline updates; verify the Termux PATH and module layout. Use only trusted archives; this is not a sandbox or a general archive validator. Run installers sequentially. The installer still overwrites files, does not handle obsolete files, hooks, config merges, conflicts, reverse dependencies or transaction rollback. No full Arch upgrade compatibility is claimed. The database update is after successful copying, but a failed copy or power loss can leave a partially upgraded module.

Tested on x86_64 Linux: XZ/ZST install and version replacement, home retention, duplicate rejection, mock repository upgrade plan/download and legacy migration. Not tested on a real Android device or a live Arch Linux ARM mirror. No vercmp binary available in test environment; actual ordering was not integration-tested.
