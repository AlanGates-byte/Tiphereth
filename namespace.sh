#!/system/bin/sh

# The launcher passes these arguments across unshare(2).
fail() { printf 'tiphereth: %s\n' "$*" >&2; exit 1; }

[ "$#" -ge 3 ] || fail 'start the session with tiphereth'
BB=$1
MODDIR=$2
CALLER_NS=$3
shift 3

NS=$("$BB" readlink /proc/self/ns/mnt) || fail 'cannot read the new mount namespace'
[ "$NS" != "$CALLER_NS" ] || fail 'unshare did not create a mount namespace'
"$BB" mount --make-rprivate / || fail 'cannot make mounts private'

WORK="$MODDIR/work"
KSU_BASE=/data/adb/ksu
LOADER=ld-linux-aarch64.so.1

[ -d "$WORK" ] || fail 'module workspace is missing'
for path in /lib /usr /.tiphereth-system /.tiphereth-old-root /.tiphereth-session; do
    if [ -e "$path" ] || [ -L "$path" ]; then
        fail "the original root already has $path"
    fi
done

RUNTIME="$MODDIR"
LIB="$RUNTIME/usr/lib"
BIN="$RUNTIME/usr/bin"

[ -x "$LIB/$LOADER" ] ||
    fail "missing or invalid $LIB/$LOADER"

[ -r "$LIB/libc.so.6" ] ||
    fail "missing $LIB/libc.so.6"
[ "$RUNTIME" != "$MODDIR" ] || BIN="$MODDIR/usr/bin"

# An empty payload keeps the existing device directories visible.
first_entry() { "$BB" find "$1" -mindepth 1 -maxdepth 1 -print -quit; }
ETC_SRC="$MODDIR/etc"

# Remove old Android configuration symlinks.
for dst in "$ETC_SRC"/* "$ETC_SRC"/.[!.]* "$ETC_SRC"/..?*; do
    [ -L "$dst" ] || continue

    case "$("$BB" readlink "$dst")" in
        /system/etc/*)
            "$BB" rm -f "$dst" ||
                fail "cannot remove $dst"
            ;;
    esac
done

# Expose Android configuration files without overwriting GNU files.
for src in /system/etc/* /system/etc/.[!.]* /system/etc/..?*; do
    [ -e "$src" ] || [ -L "$src" ] || continue

    dst="$ETC_SRC/${src##*/}"

    [ -e "$dst" ] || [ -L "$dst" ] ||
        "$BB" ln -s "$src" "$dst" ||
        fail "cannot link $src"
done

etc_entry=$(first_entry "$ETC_SRC") || fail 'cannot inspect module etc'
if [ -z "$etc_entry" ] && [ -d /etc ]; then
    ETC_SRC=/etc
fi
USR_BIN="$MODDIR/usr/bin"
bin_entry=$(first_entry "$USR_BIN") || fail 'cannot inspect module usr/bin'
if [ -z "$bin_entry" ]; then
    if [ "$RUNTIME" = "$KSU_BASE" ] && [ -d "$KSU_BASE/usr/bin" ]; then
        USR_BIN="$KSU_BASE/usr/bin"
    elif [ "$BIN" != "$USR_BIN" ] && [ -d "$BIN" ]; then
        USR_BIN="$BIN"
    elif [ -d "$KSU_BASE/bin" ]; then
        USR_BIN="$KSU_BASE/bin"
    fi
fi

# Snapshot Android's mounts before mounting the workspace. Only the work
# directory's ancestors need plain binds. Recursive binds elsewhere keep
# Android's nested mounts and avoid copying the workspace into the new root.
PLAN=$("$BB" awk -v work="$WORK" '
    $5 != "/" { mounted[$5] = 1 }
    END {
        for (path in mounted) {
            if (path == work || index(path, work "/") == 1) continue
            parent = path
            covered = 0
            while (sub(/\/[^\/]+$/, "", parent) && parent != "") {
                if (parent in mounted && index(work, parent "/") != 1) {
                    covered = 1
                    break
                }
            }
            if (covered) continue
            depth = gsub(/\//, "/", path)
            mode = index(work, path "/") == 1 ? "bind" : "rbind"
            escaped = path
            gsub(/\\/, "\\0", escaped)
            print depth, mode, escaped
        }
    }
' /proc/self/mountinfo) || fail 'cannot list Android mounts'
PLAN=$(printf '%s\n' "$PLAN" | "$BB" sort -n) || fail 'cannot sort Android mounts'

"$BB" mount -t tmpfs -o mode=0700,nosuid,nodev tmpfs "$WORK" || fail 'cannot mount the workspace'
EXTRA="$WORK/extra"
LOWER="$WORK/lower"
MERGED="$WORK/merged"
"$BB" mkdir -p "$EXTRA/etc" "$EXTRA/.tiphereth-system" "$EXTRA/usr" "$EXTRA/.tiphereth-old-root" "$LOWER" "$MERGED" ||
    fail 'cannot create overlay directories'

"$BB" ln -s system/bin "$EXTRA/bin" || fail 'cannot create /bin alias'
"$BB" ln -s usr/lib "$EXTRA/lib" || fail 'cannot create /lib alias'
"$BB" ln -s usr/var "$EXTRA/var" ||
    fail 'cannot create /var alias'
"$BB" ln -s usr/home "$EXTRA/home" ||
    fail 'cannot create /home alias'
"$BB" ln -s usr/lib "$EXTRA/lib64" ||
    fail 'cannot create /lib64 alias'
"$BB" ln -s usr/master "$EXTRA/master" ||
    fail 'cannot create /master alias'
# The read-only session marker lets descendants reuse this exact namespace.
printf '%s\n%s\n' "$NS" "$BIN" > "$EXTRA/.tiphereth-session" || fail 'cannot record the session'

ORIGINAL_CWD=$(pwd -P) || ORIGINAL_CWD=/
"$BB" mount -o bind / "$LOWER" || fail 'cannot bind the Android root'
"$BB" mount -t overlay -o "ro,lowerdir=$EXTRA:$LOWER" overlay "$MERGED" || fail 'cannot mount the root overlay'

while IFS=' ' read -r depth mode escaped; do
    [ -n "$depth" ] || continue
    case $escaped in
        *'\'*) path=$("$BB" printf '%b.' "$escaped"); path=${path%.} ;;
        *) path=$escaped ;;
    esac
    case $path in /etc|/etc/*|/bin|/bin/*) continue ;; esac
    [ -e "$path" ] || continue
    [ -e "$MERGED$path" ] || fail "missing mount target $path in the new root"
    "$BB" mount -o "$mode" "$path" "$MERGED$path" || fail "cannot restore the Android mount $path"
done <<MOUNTS
$PLAN
MOUNTS

"$BB" mount -o rbind "$MODDIR/etc" "$MERGED/etc" ||
    fail 'cannot bind /etc'
# Keep a live copy of the Android bin mount tree, including manager-provided
# file mounts. Relative symlinks in that tree still resolve against the real
# Android bin directory. The GNU layer supplies executables at their usual names.
ANDROID_BIN=/.tiphereth-system/bin
[ ! -L "$MERGED/system" ] && [ ! -L "$MERGED/system/bin" ] && [ -d "$MERGED/system/bin" ] ||
    fail 'expected a physical /system/bin directory on Android'
"$BB" mount -o rbind /system "$MERGED/.tiphereth-system" || fail 'cannot retain Android binaries'
FALLBACK="$WORK/android-commands"
GUARDS="$WORK/shell-commands"
"$BB" mkdir "$FALLBACK" "$GUARDS" || fail 'cannot prepare command directories'
link_android_commands() {
    set --
    for file in /system/bin/* /system/bin/.[!.]* /system/bin/..?*; do
        [ -e "$file" ] || [ -L "$file" ] || continue
        set -- "$@" "$ANDROID_BIN/${file##*/}"
    done
    [ "$#" -eq 0 ] || "$BB" ln -s "$@" "$FALLBACK"
}
link_android_commands || fail 'cannot expose Android binaries'
for name in sh mksh toybox linker linker64 su; do
    if [ -e "/system/bin/$name" ] || [ -L "/system/bin/$name" ]; then
        "$BB" ln -s "$ANDROID_BIN/$name" "$GUARDS/$name" || fail "cannot preserve Android $name"
    fi
done

"$BB" mount -o bind "$MODDIR/usr" "$MERGED/usr" ||
    fail 'cannot bind /usr'

"$BB" mount -o remount,bind,rw,suid,nodev,noatime "$MODDIR/usr" "$MERGED/usr" ||
    fail 'cannot enable suid on /usr'

if [ "$RUNTIME" != "$MODDIR" ]; then
    "$BB" mount -o bind "$LIB" "$MERGED/usr/lib" ||
        fail 'cannot mount the glibc runtime'
fi

cd "$MERGED" || fail 'cannot enter the new root'
"$BB" pivot_root . .tiphereth-old-root || fail 'pivot_root failed'
cd / || fail 'cannot enter / after pivot_root'
"$BB" umount -l /.tiphereth-old-root || fail 'cannot detach the old root'
cd "$ORIGINAL_CWD" 2>/dev/null || cd / || fail 'cannot restore working directory'

"$BB" mkdir -p /dev/shm ||
    fail 'cannot create /dev/shm'

"$BB" mount -t tmpfs -o mode=1777,nosuid,nodev,noexec tmpfs /dev/shm ||
    fail 'cannot mount /dev/shm'
    
exec /system/bin/sh "$MODDIR/session.sh" "$BB" "$BIN" "$CALLER_NS" "$@"
