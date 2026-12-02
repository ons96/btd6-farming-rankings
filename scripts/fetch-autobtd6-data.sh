#!/usr/bin/env bash
# Fetch the small AutoBTD6 data files this pipeline reads.
# Pinned to a commit so runs are reproducible; bump both values to refresh.
set -euo pipefail

repo="${AUTOBTD6_REPO:-ANRAR4/AutoBTD6}"
commit="${AUTOBTD6_COMMIT:-7c49654dba112221d3b6cd5a9df597ca7f55af2d}"
dest="${1:-AutoBTD6-data}"

mkdir -p "$dest"
for file in version.txt maps.json gamemodes.json playthrough_stats.json; do
  curl -fsSL "https://raw.githubusercontent.com/${repo}/${commit}/${file}" -o "${dest}/${file}"
done

echo "fetched ${repo}@${commit} (v$(cat "${dest}/version.txt")) into ${dest}/"
