#!/system/bin/sh
# GNU/Android overlay package installer; trusted archives only.
set -eu
MODULES=${GNU_ANDROID_MODULE:-/data/adb/modules/gnu_android}
STAGING=${GNU_ANDROID_STAGING:-/data/local/tmp}
TOOLS=${GNU_ANDROID_TOOLBIN:-/usr/bin}
PATH="$TOOLS:$PATH"; export PATH
umask 077
[ "$(id -u)" = 0 ] || { echo 'Root required' >&2; exit 1; }
[ -d "$MODULES/usr" ] && [ -d "$MODULES/etc" ] || { echo 'GNU/Android module not found' >&2; exit 1; }
[ -d "$STAGING" ] || exit 1
# Default: process archives in the standard package staging directory.
# Explicit arguments restrict installation to the named archives.
if [ "$#" -eq 0 ]; then
    set -- "$STAGING"/*.pkg.tar.xz "$STAGING"/*.pkg.tar.zst
    default=1
else
    default=0
fi
# Keep the extraction tree private and unique. The module directory is not
# writable by the ordinary Android shell user.
WORK=$(mktemp -d "$MODULES/.pkg-install.XXXXXXXX")
trap 'rm -rf -- "$WORK"' EXIT
trap 'exit 1' HUP INT TERM
mkdir "$WORK/root"
: > "$WORK/new.tsv"
: > "$WORK/archives"
DB="$MODULES/usr/var/lib/pacfetch"
for PKG do
    if [ ! -f "$PKG" ] || [ -L "$PKG" ]; then
        [ "$default" = 1 ] && continue
        echo "Missing or symlink archive: $PKG" >&2; exit 1
    fi
    case "$PKG" in *.pkg.tar.xz|*.pkg.tar.zst) ;; *) echo 'Unsupported archive' >&2; exit 1;; esac
    case "$PKG" in *'
'*) echo 'Newline in archive path' >&2; exit 1;; esac
    echo "Extracting: $PKG"
    # Work on a private snapshot, not an archive that can change mid-extraction.
    cp -- "$PKG" "$WORK/archive"
    if ! tar -xOf "$WORK/archive" .PKGINFO > "$WORK/info" 2>/dev/null; then
        tar -xOf "$WORK/archive" ./.PKGINFO > "$WORK/info"
    fi
    NAME=$(sed -n 's/^pkgname = //p' "$WORK/info")
    VERSION=$(sed -n 's/^pkgver = //p' "$WORK/info")
    ARCH=$(sed -n 's/^arch = //p' "$WORK/info")
    case "$NAME" in ''|*[!a-zA-Z0-9@._+-]*|.|..) echo 'Invalid pkgname' >&2; exit 1;; esac
    case "$VERSION" in ''|*[[:space:]]*) echo 'Invalid pkgver' >&2; exit 1;; esac
    case "$ARCH" in aarch64|any) ;; *) echo "Unsupported architecture: $ARCH" >&2; exit 1;; esac
    if awk -F '\t' -v n="$NAME" '$1==n { found=1 } END { exit !found }' "$WORK/new.tsv"; then
        echo "Duplicate package in batch: $NAME" >&2; exit 1
    fi
    case "$NAME" in glibc|gcc-libs|libgcc|libstdc++|openssl)
        if [ -e /.gnu-android-session ] || [ "$TOOLS" = /usr/bin ]; then
            echo "Core runtime package $NAME: use offline Termux tools outside GNU/Android" >&2; exit 1
        fi;;
    esac
    # GNU tar detects compression from the contents, not the extension.
    tar -xpf "$WORK/archive" -C "$WORK/root" --exclude=.PKGINFO \
        --exclude=.BUILDINFO --exclude=.MTREE --exclude=.INSTALL --exclude=.CHANGELOG
    printf '%s\t%s\n' "$NAME" "$VERSION" >> "$WORK/new.tsv"
    printf '%s\n' "$PKG" >> "$WORK/archives"
done
[ -s "$WORK/new.tsv" ] || { echo 'No packages found' >&2; exit 1; }
# Do not allow packages to replace the user's home or the package database.
for p in usr etc var usr/var usr/var/lib var/lib; do
    if [ -L "$WORK/root/$p" ]; then echo "Unexpected symlink: $p" >&2; exit 1; fi
done
for p in usr/home usr/var/lib/pacfetch var/lib/pacfetch; do
    if [ -e "$WORK/root/$p" ] || [ -L "$WORK/root/$p" ]; then
        echo "Protected path in package: $p" >&2; exit 1
    fi
done
# Prepare new metadata BEFORE modifying the payload; publish only after copies succeed.
mkdir -p "$DB"
OLD="$DB/installed.tsv"
[ ! -L "$OLD" ] || exit 1
[ -f "$OLD" ] || printf 'name\tversion\n' > "$OLD"
awk -F '\t' 'BEGIN {OFS="\t"} FNR==1 && $1=="name" && $2=="version" {next} NF==2 {v[$1]=$2; next} {exit 1} END {for(n in v) print n,v[n]}' "$OLD" "$WORK/new.tsv" > "$WORK/merged.tsv"
printf 'name\tversion\n' > "$WORK/versions"
LC_ALL=C sort "$WORK/merged.tsv" >> "$WORK/versions"
if [ -f "$MODULES/installed.txt" ]; then cat "$MODULES/installed.txt" > "$WORK/names"; else : > "$WORK/names"; fi
cut -f1 "$WORK/new.tsv" >> "$WORK/names"
LC_ALL=C sort -u "$WORK/names" > "$WORK/names.sorted"
echo 'Installing packages...'
for dir in usr etc var; do
    if [ -d "$WORK/root/$dir" ]; then
        target="$MODULES/$dir"
        [ "$dir" != var ] || target="$MODULES/usr/var"
        mkdir -p "$target"
        cp -av --remove-destination "$WORK/root/$dir/." "$target/"
    fi
done
chmod 644 "$WORK/versions" "$WORK/names.sorted"
mv -fT -- "$WORK/versions" "$OLD"
mv -fT -- "$WORK/names.sorted" "$MODULES/installed.txt"
echo 'Installation completed.'
# Keep original downloads by default for verification/recovery. Set
# GNU_ANDROID_CLEAN=1 to remove only archives used in a successful batch.
if [ "${GNU_ANDROID_CLEAN:-0}" = 1 ]; then
    while IFS= read -r PKG; do rm -f -- "$PKG"; done < "$WORK/archives"
fi
