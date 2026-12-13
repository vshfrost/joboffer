#!/usr/bin/env bash
# Запускати з кореня повного Git checkout (Linux x86_64).
set -euo pipefail

if [[ $(git rev-parse --is-shallow-repository) == true ]]; then
  echo "Для сканування секретів потрібна повна історія Git." >&2
  exit 1
fi

scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
curl -fsSL https://github.com/gitleaks/gitleaks/releases/download/v8.30.0/gitleaks_8.30.0_linux_x64.tar.gz -o "$scratch/archive"
echo "79a3ab579b53f71efd634f3aaf7e04a0fa0cf206b7ed434638d1547a2470a66e  $scratch/archive" | sha256sum -c --status
tar -xzf "$scratch/archive" -C "$scratch" gitleaks

scan=("$scratch/gitleaks" --no-banner --redact --config "$PWD/.gitleaks.toml")
"${scan[@]}" git --log-opts=--all .

# Копіюємо робочі версії файлів, включно з новими. Локальні ігноровані файли поза перевіркою.
mkdir "$scratch/tree"
git ls-files --cached --others --exclude-standard -z |
  while IFS= read -r -d '' path; do
    if [[ -f $path && ! -L $path ]]; then printf '%s\0' "$path"; fi
  done | tar -cf - --null -T - | tar -xf - -C "$scratch/tree"
(cd "$scratch/tree" && "${scan[@]}" dir .)
