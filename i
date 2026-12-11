#!/bin/sh
set -eu

DOWNLOAD_BASE="${PINGFLOW_CDN_BASE:-https://cdn.jsdelivr.net/gh/lostornot/pingflow-tcp@v0.6.2}"
EXPECTED_SHA256="aa7c32ab51e444ac04d88caa8dc5df97e006fe31298ca8f9f01f8b2d0d99d0fd"
EXPECTED_QUICK_SHA256="6b5ec24e2f345c52c7f0afb516aeb7e198cb0f5a57bab4848c64d19f3232fe24"

if [ "${1:-}" = "--run" ]; then
    shift
fi

if ! command -v python3 >/dev/null 2>&1; then
    echo "pingflow CDN runner: python3 is required" >&2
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
        echo "pingflow CDN runner: curl or wget is required" >&2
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
        echo "pingflow CDN runner: sha256sum or shasum is required" >&2
        exit 1
    fi

    if [ "$actual_checksum" != "$expected" ]; then
        echo "pingflow CDN runner: checksum verification failed for ${label}" >&2
        exit 1
    fi
}

download "${DOWNLOAD_BASE}/pingflow" "${temporary_dir}/pingflow"
verify_sha256 "${temporary_dir}/pingflow" "$EXPECTED_SHA256" "pingflow"

use_quick=0
case "${1:-}" in
    ""|--probe|--ssh|--menu|-s|--server)
        use_quick=1
        ;;
esac

if [ "$use_quick" -eq 1 ]; then
    download "${DOWNLOAD_BASE}/pingflow-quick" "${temporary_dir}/pingflow-quick"
    verify_sha256 "${temporary_dir}/pingflow-quick" "$EXPECTED_QUICK_SHA256" "pingflow-quick"
    chmod 0755 "${temporary_dir}/pingflow" "${temporary_dir}/pingflow-quick"
    PINGFLOW_BIN="${temporary_dir}/pingflow" python3 "${temporary_dir}/pingflow-quick" "$@"
    exit $?
fi

exec 3<"${temporary_dir}/pingflow"
rm -rf "$temporary_dir"
trap - EXIT HUP INT TERM
exec python3 - "$@" <&3
