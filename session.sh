#!/system/bin/sh

# Run only after the launcher has selected the session namespace.
BB=$1
BIN=$2
CALLER_NS=$3
shift 3
fail() { printf 'tiphereth: %s\n' "$*" >&2; exit 1; }

export PATH="/usr/bin:$BIN:/system/bin:/system/xbin:/data/adb/ksu/bin/"
if [ "${1-}" = --check ]; then
    /system/bin/sh -c 'printf "%s\n" "Android shell: OK"' || fail 'Android shell failed'
    if [ -x /system/bin/getenforce ]; then
        printf 'SELinux: '
        /system/bin/getenforce
    fi
    NS=$("$BB" readlink /proc/self/ns/mnt) || fail 'cannot read the session namespace'
    printf 'Mount namespace: %s (caller %s)\n' "$NS" "$CALLER_NS"
    printf 'GNU binaries: %s\n' "$BIN"
    "/lib/ld-linux-aarch64.so.1" --version || fail 'glibc loader failed'
    GETCONF=/usr/bin/getconf
    if [ ! -x "$GETCONF" ] || [ "$GETCONF" -ef /.tiphereth-system/bin/getconf ]; then
        GETCONF="$BIN/getconf"
    fi
    if [ "$BIN" = "${0%/*}/usr/bin" ] && [ ! -e "$GETCONF" ]; then
        /lib/libc.so.6 || fail 'direct execution of libc.so.6 failed'
        printf '%s\n' 'glibc OK (loader and libc.so.6 executed; optional GNU getconf absent)'
        exit 0
    fi
    [ -x "$GETCONF" ] || fail "missing GNU getconf at $GETCONF"
    result=$("$GETCONF" GNU_LIBC_VERSION) || fail 'direct execution of GNU getconf failed'
    case "$result" in
        'glibc '*) printf 'GNU getconf: %s\n' "$result" ;;
        *) fail "unexpected GNU_LIBC_VERSION output: $result" ;;
    esac
    exit 0
fi

if [ "${1-}" = -- ]; then
    shift
    exec "$@"
fi
cd "$HOME" || exit 1
exec /usr/bin/sudo -i
