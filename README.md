<div align="center">

# Tiphereth

**Dual libc. One kernel.**

A native GNU userspace framework for rooted AArch64 Android devices.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Architecture](https://img.shields.io/badge/architecture-AArch64-informational)
![Platform](https://img.shields.io/badge/platform-Android-3DDC84)
![Status](https://img.shields.io/badge/status-active%20development-orange)

[Releases](https://github.com/AlanGates-byte/Tiphereth/releases) · [Issues](https://github.com/AlanGates-byte/Tiphereth/issues)

*Be the same, but not the same.*

</div>

## Overview

Tiphereth (formerly **GNU/Android**) extends Android with a native GNU/Linux userspace. It allows GNU glibc and Android Bionic to coexist on the same Linux kernel, within an on-demand private mount namespace.

Rather than placing a separate Linux distribution inside Android, Tiphereth builds a hybrid filesystem view that preserves the Android environment while exposing GNU libraries, applications and development tools at conventional Linux paths.

Android remains Android. GNU software remains GNU software. Neither needs to replace the other.

## Features

- **Dual libc:** glibc and Bionic coexist, with their respective dynamic linkers and applications.
- **Native execution:** compatible AArch64 ELF binaries run directly on the CPU and Linux kernel, without CPU emulation or a continuous syscall translation layer.
- **On-demand sessions:** a private mount namespace, created when needed, keeps session mount changes separate from the host mount namespace.
- **Conventional filesystem layout:** module-backed, persistent GNU directories such as `/usr`, `/etc` and `/var`.
- **Android interoperability:** existing Android commands, mounts and device interfaces remain accessible, including the shared `/dev`.
- **GNU development environment:** Bash, Coreutils, glibc, GCC and other development tools, depending on the installed payload.
- **Arch Linux ARM ecosystem:** fetch, install and build compatible packages without requiring a complete Arch Linux installation or libalpm-based package management.
- **No mandatory Termux runtime:** a prepared Tiphereth installation operates independently of Termux. Some bootstrap workflows may use Termux tools.

## Architecture

```text
                    Tiphereth session
    +-------------------------+-------------------------+
    |     Android userspace   |      GNU userspace      |
    |                         |                         |
    |     Bionic / ART        |      glibc / Bash       |
    |     Android tools       |      GNU Coreutils      |
    |     /system/bin         |      /usr/bin           |
    +-------------------------+-------------------------+
    |            Hybrid filesystem view                 |
    |     Private mount namespace + OverlayFS + binds    |
    +---------------------------------------------------+
    |      Shared Android device and kernel interfaces   |
    |                  /dev  /proc  /sys                |
    +---------------------------------------------------+
    |                 Linux kernel (AArch64)             |
    +---------------------------------------------------+
```

The launcher creates a mount namespace using `unshare`, makes mount propagation private, and assembles the hybrid root using OverlayFS and bind mounts. `pivot_root` switches the session to the resulting filesystem view. The original Android environment is retained where needed.

This is not a conventional chroot or PRoot distribution, nor a virtual machine. Tiphereth uses native Linux filesystem and process mechanisms to extend the existing Android userspace.

### Filesystem layout

| Path | Purpose |
| --- | --- |
| `/usr/bin` | GNU applications and command-line tools |
| `/usr/lib` | glibc, the GNU dynamic linker and GNU libraries |
| `/usr/include` | Development headers, when installed |
| `/usr/home` | Default working home directory in the intended layout |
| `/lib` | GNU library and ELF interpreter path |
| `/etc` | GNU configuration alongside exposed Android configuration entries |
| `/var` | Persistent application data, backed by `/usr/var` |
| `/system/bin` | Android's native commands and Bionic applications |
| `/dev`, `/proc`, `/sys` | Existing Android device and kernel interfaces |

Inside recent Tiphereth sessions, GNU commands take precedence in `PATH`. Use absolute paths when you need a specific implementation. Legacy GNU/Android versions may use a different search order.

The two C libraries are available to different processes; this does not imply that arbitrary Bionic and glibc shared objects are ABI-compatible or can be loaded interchangeably into one process.

## Requirements

- A rooted **AArch64 (ARM64) Android** device.
- A root manager supporting Magisk-compatible modules and the required mount operations, with BusyBox available.
- Kernel support for mount namespaces, OverlayFS, tmpfs, bind mounts and `pivot_root`.
- Sufficient storage for the GNU runtime and any additional packages or build artifacts.
- Compatible AArch64 GNU packages and a working glibc dynamic linker.

**Reference test device:** Google Pixel 8 Pro (`husky`), Android 17, Linux 6.1, with a KernelSU-compatible root environment (including FinaSU).

Other devices, kernel configurations and root managers may work, but compatibility is not guaranteed. SELinux policy and root permissions may affect the available functionality.

## Editions

| | Standard / Full | Framework |
| --- | --- | --- |
| GNU userspace | Prebuilt | User-provided |
| glibc runtime | Included | Bootstrap required |
| GNU utilities | Included, depending on release | Install as needed |
| Intended audience | Ready-to-use GNU environment | Custom or minimal userspace builders |

Edition names and availability may vary by release. See the release notes for the exact included software, installation steps and known issues. Older releases may still carry the GNU/Android name.

## Getting started

### 1. Install the module

1. Download an appropriate module ZIP from [GitHub Releases](https://github.com/AlanGates-byte/Tiphereth/releases), or use a published module archive from the repository if no release is available.
2. Install the ZIP through a compatible root manager.
3. Reboot if required by the root manager.
4. If using the Framework Edition, bootstrap a compatible GNU runtime before launching the session.

### 2. Launch a session

From an authorized Android root shell:

```sh
unset ENV BASH_ENV
/data/adb/modules/tiphereth/tiphereth-shell
```

Check the environment and glibc runtime:

```sh
/data/adb/modules/tiphereth/tiphereth-shell --check
```

Execute a single command without opening an interactive shell:

```sh
/data/adb/modules/tiphereth/tiphereth-shell -- /usr/bin/bash --version
```

> **Version compatibility:** use the launcher actually included in your module. Earlier GNU/Android builds use `/data/adb/modules/gnu_android/gnu-shell`. If a newer build names its launcher `tiphereth`, substitute that filename in the examples above.

### 3. Use both environments

```sh
# GNU Coreutils
/usr/bin/ls --version

# Android's native command
/system/bin/ls /

# Confirm the GNU C library
/usr/bin/getconf GNU_LIBC_VERSION

# Query the Android system
/system/bin/getprop ro.build.version.release

# Use GNU tools to process Android command output
/system/bin/ls /system/bin | /usr/bin/grep '^am$'
```

Leave the interactive session with `exit`. Module-backed files persist across sessions. Running services or child processes may keep a session namespace alive after its initiating shell exits.

### Framework bootstrap

The Framework Edition intentionally omits a ready-to-use GNU runtime. Install compatible AArch64 packages containing glibc, its dynamic linker, and the GNU tools and libraries needed for your environment.

Use the bootstrap utilities provided with your release. Legacy Framework builds use `tools/pacfetch.py` and `tools/install-bootstraping.sh`; later packaged builds may use a different tool layout. The legacy bootstrap installer uses Termux utilities to unpack the packages before the GNU runtime is available.

Review package authenticity and the selected payload before installation, then use the launcher with `--check` to verify the resulting environment.

## The Tiphereth toolchain

Tiphereth uses small, focused tools rather than requiring a complete distribution stack. Some tools are also useful outside Android, including on custom GNU/Linux systems.

| Tool | Responsibility |
| --- | --- |
| `pacfetch` | Resolve dependencies and download compatible Arch packages |
| `install.sh` | Extract reviewed package payloads into the module |
| `makepkg-lite` | Build packages from supported PKGBUILD recipes |
| `systemctl-sysvinit` | Provide a limited `systemctl`-style interface for services without running systemd |

Tool availability depends on the release. The standalone tools are candidates for independent development and distribution.

### pacfetch

A lightweight Arch package fetching and dependency-resolution utility. Fetching and installation are intentionally separate operations.

When the command wrapper is installed:

```sh
pacfetch --help
pacfetch git
```

The underlying Python script can also be used directly. Supported versions can read configured mirrors, resolve dependencies and validate downloaded archives against repository metadata. Consult `--help` for the exact supported flags.

Package hashes provide integrity checking against the selected metadata, not an independent guarantee of authenticity. Verify package signatures through a trusted workflow before installing.

### Package installation

The module's package installer merges supported package archives (`.pkg.tar.zst` and `.pkg.tar.xz`) into the GNU payload. Its installation model is deliberately simpler than pacman.

Review downloaded packages and use a dedicated, clean staging directory before running the installer supplied with your release. Package operations may overwrite existing files; the installer is not a transactional package manager.

### makepkg-lite

A lightweight PKGBUILD builder that does not require a complete Arch Linux environment or pacman. It supports a subset of Arch packaging conventions, standard build functions, and common archive formats.

Run from a directory containing a compatible `PKGBUILD`:

```sh
makepkg-lite --help
makepkg-lite -p PKGBUILD -j 4 -o /data/local/tmp
```

Run builds as an unprivileged user where supported. PKGBUILDs are executable shell code. Only build recipes from trusted sources, especially when working with root permissions.

### systemctl-sysvinit (experimental)

Use systemd-style service definitions without running systemd as PID 1.

The experimental `systemctl` compatibility tool interprets a restricted subset of `.service` units and can dispatch traditional `/etc/init.d` scripts. It does not replace Android init or implement the full systemd service manager.

For builds that include the tool:

```sh
systemctl --version
systemctl status example.service
systemctl start example.service
systemctl stop example.service
```

Replace `example.service` with an installed, supported service. Advanced systemd unit types, dependencies, activation mechanisms and boot-time semantics should not be assumed to work. Enabling a service is not a guarantee that Android will start it automatically.

## Performance

Tiphereth performs its main setup work when creating a session. After initialization, compatible GNU and Android binaries execute natively on the device, using the same kernel and CPU.

OverlayFS and filesystem lookups can introduce overhead; performance also depends on storage, kernel configuration and the workload. No universal benchmark or zero-overhead claim is made.

## Limitations and security

- Tiphereth is not a complete Arch Linux distribution, a virtual machine, or a security sandbox.
- Not every Arch Linux ARM package is compatible. Software requiring a conventional GNU init system, specific kernel features, desktop services or unavailable drivers may need adaptation.
- The package tools do not offer the complete transaction, rollback, ownership tracking or hook semantics of pacman.
- A private mount namespace does not provide isolation from Android data, devices, processes or networks. Root applications retain the permissions granted to them by the host and its SELinux policy.
- Bionic and glibc have distinct ABIs. Cross-runtime interoperability generally occurs at the process, file or IPC level unless a suitable compatibility layer is provided.
- Updating the active glibc runtime or dynamic linker can break a running environment. Perform such updates from a separate maintenance shell and keep backups.
- This is an actively developed hobby project. Keep a recovery method available and back up important data before installing or upgrading.

## Development direction

- Improve runtime compatibility, bootstrap reliability and documentation.
- Develop `pacfetch`, `makepkg-lite` and `systemctl-sysvinit` as reusable tools for non-Arch environments, including Linux From Scratch and other custom GNU/Linux systems.
- Expand service compatibility without requiring systemd as the host init system.
- Explore optional graphics interoperability and on-device AI workloads.
- Explore portability to other compatible platforms, subject to kernel and userspace constraints.

These are development goals, not guarantees of current support or release dates.

## Contributing

Bug reports, compatibility results, documentation improvements and patches are welcome.

When reporting an issue, include the device model, Android and kernel versions, root manager, Tiphereth version and edition, the output of the launcher with `--check`, and a minimal reproduction with relevant errors. Remove sensitive information from logs before posting.

[Open an issue](https://github.com/AlanGates-byte/Tiphereth/issues) or submit a pull request.

## License and credits

The Tiphereth framework is distributed under the [MIT License](LICENSE). Bundled software and third-party components remain subject to their respective licenses.

Tiphereth is an independent project and is not affiliated with Android, GNU, Arch Linux ARM, KernelSU, Magisk or their maintainers. Thanks to the Linux, GNU, AOSP, Arch Linux ARM and wider open-source communities for the foundations that make this project possible.

---

<div align="center">

**Tiphereth — Dual libc. One kernel.**

*Face the Bionic, Build the glibc.*

</div>
