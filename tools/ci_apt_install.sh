#!/usr/bin/env bash
# Install system packages on a GitHub Linux runner:  bash tools/ci_apt_install.sh PACKAGE...
#
# Everything here except the install itself is armour against the runner's package
# mirror, and it was paid for: on 2026-08-19 one `apt-get update` burned a job's whole
# 20-minute budget three times in a row. The log said `Ign: http://azure.archive.ubuntu.com/...`
# four times per index list, then went silent for 15 minutes 39 seconds. Nothing in the
# repository had changed - GitHub's image points apt at a mirror that stopped answering,
# and `apt-get update` has no timeout of its own. So this script
#
#   * touches apt only when a package is actually missing;
#   * rewrites that mirror to the one that answered (the fallback apt was already
#     limping towards);
#   * bounds every apt call, so a dead mirror costs a minute and a clear error.
set -euo pipefail

missing=()
for package in "$@"; do
  dpkg -s "$package" >/dev/null 2>&1 || missing+=("$package")
done
if [ "${#missing[@]}" -eq 0 ]; then
  echo "already on the image: $*"
  exit 0
fi
echo "installing: ${missing[*]}"

# The mirror is NOT in sources.list on these images: it is in a MIRRORLIST that
# sources.list points at (`Get:1 file:/etc/apt/apt-mirrors.txt Mirrorlist [144 B]`).
for source in /etc/apt/apt-mirrors.txt /etc/apt/sources.list \
              /etc/apt/sources.list.d/*.sources /etc/apt/sources.list.d/*.list; do
  if [ -f "$source" ]; then
    sudo sed -i 's|azure.archive.ubuntu.com|archive.ubuntu.com|g' "$source"
  fi
done

# The image ships package lists, so the cheap path is to install without refreshing them.
# `apt-get update` is the network-bound half, worth paying for only when the lists really
# are too old for the package.
if ! sudo timeout 180 apt-get install -y --no-install-recommends "${missing[@]}"; then
  echo "install from the shipped lists failed - refreshing them"
  sudo timeout 240 apt-get update \
    -o Acquire::Retries=2 \
    -o Acquire::http::Timeout=15 -o Acquire::https::Timeout=15
  sudo timeout 240 apt-get install -y --no-install-recommends "${missing[@]}"
fi
