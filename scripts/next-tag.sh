#!/usr/bin/env bash
# Наступний тег релізу: друкує vX.Y.(Z+1) від найбільшого тега формату vX.Y.Z або нічого (вихід 0).
# Нічого — якщо таких тегів ще нема (перший тег ставить власник) або HEAD уже має такий тег.
# Теги іншого формату (v2, foo, v2.0.0-rc1) ігноруються. Запуск у git-репо з усіма тегами:
# у GitHub Actions — після checkout з fetch-depth: 0. Тег скрипт не ставить.
set -euo pipefail

release='^v[0-9]+\.[0-9]+\.[0-9]+$'

if git tag --points-at HEAD | grep -qE "$release"; then
  exit 0
fi

# `|| true`: grep без збігів завершується з 1, а це не помилка.
latest="$(git tag --list 'v*' --sort=-v:refname | { grep -E "$release" || true; } | head -n 1)"
[ -n "$latest" ] || exit 0

IFS=. read -r major minor patch <<<"${latest#v}"
echo "v$major.$minor.$((patch + 1))"
