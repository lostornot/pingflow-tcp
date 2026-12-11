#!/bin/sh
set -eu

DOWNLOAD_BASE="${PINGFLOW_DOWNLOAD_BASE:-${PINGFLOW_CDN_BASE:-https://raw.githubusercontent.com/lostornot/pingflow-tcp/0f56ad714108f9a1e1e25a8a020c5d2b1f1fa77b}}"
EXPECTED_SHA256="1c658e972593424ef3a73fe6f1ae4be581e2f9285a74a672dd04a11ec67e460e"
EXPECTED_QUICK_SHA256="b477bfb4e9d7a0b1da92e71b6901dfbcb7f80e21f1cbaf0af3f19e8c94e89a35"

if [ "${1:-}" = "--run" ]; then
    shift
fi

if ! command -v python3 >/dev/null 2>&1; then
    echo "pingflow launcher: python3 is required" >&2
    exit 1
fi

temporary_dir="$(mktemp -d)"
trap 'rm -rf "$temporary_dir"' EXIT HUP INT TERM

download() {
    source_url="$1"
    destination="$2"
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL "$source_url" -o "$destination"
    elif command -v wget >/dev/null 2>&1; then
        wget -qO "$destination" "$source_url"
    else
        echo "pingflow launcher: curl or wget is required" >&2
        exit 1
    fi
}

verify_sha256() {
    file_path="$1"
    expected="$2"
    label="$3"
    if command -v sha256sum >/dev/null 2>&1; then
        actual_checksum="$(sha256sum "$file_path" | awk '{ print $1 }')"
    elif command -v shasum >/dev/null 2>&1; then
        actual_checksum="$(shasum -a 256 "$file_path" | awk '{ print $1 }')"
    else
        echo "pingflow launcher: sha256sum or shasum is required" >&2
        exit 1
    fi

    if [ "$actual_checksum" != "$expected" ]; then
        echo "pingflow launcher: checksum verification failed for ${label}" >&2
        exit 1
    fi
}

download "${DOWNLOAD_BASE}/pingflow" "${temporary_dir}/pingflow"
verify_sha256 "${temporary_dir}/pingflow" "$EXPECTED_SHA256" "pingflow"

use_quick=0
is_server=0
case "${1:-}" in
    ""|--probe|--ssh|--ssh=*|--menu)
        use_quick=1
        ;;
    -s|--server)
        use_quick=1
        is_server=1
        ;;
esac

if [ "$use_quick" -eq 1 ]; then
    if download "${DOWNLOAD_BASE}/pingflow-quick" "${temporary_dir}/pingflow-quick" 2>/dev/null; then
        verify_sha256 "${temporary_dir}/pingflow-quick" "$EXPECTED_QUICK_SHA256" "pingflow-quick"
        chmod 0755 "${temporary_dir}/pingflow" "${temporary_dir}/pingflow-quick"
        PINGFLOW_BIN="${temporary_dir}/pingflow" python3 "${temporary_dir}/pingflow-quick" "$@"
        exit $?
    fi

    if [ "$is_server" -ne 1 ]; then
        echo "pingflow launcher: failed to download pingflow-quick" >&2
        exit 1
    fi
fi

exec 3<"${temporary_dir}/pingflow"
rm -rf "$temporary_dir"
trap - EXIT HUP INT TERM
exec python3 - "$@" <&3
