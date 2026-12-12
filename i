#!/bin/sh
set -eu

DOWNLOAD_BASE="${PINGFLOW_DOWNLOAD_BASE:-${PINGFLOW_CDN_BASE:-https://raw.githubusercontent.com/lostornot/pingflow-tcp/dafb60c1e316bc6a25e0bcb42cfcda16dd4adbae}}"
EXPECTED_SHA256="d3cd6d36beccc1b2de37329f8e97267949c50d2ee3e21857b8dda2edf2401a1e"
EXPECTED_QUICK_SHA256="75928a306eae8e3792be55e34c9df16ff75331b765d2b308ea3ada0442a9294b"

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
