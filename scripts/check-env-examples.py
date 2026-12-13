#!/usr/bin/env python3
"""Перевірити приклади змінних відносно поточного каталогу."""
import re
import sys
from pathlib import Path

allowed = {"", "change-me", "change-me-at-least-32-characters-long", "e2e-test-only"}
assignment = re.compile(
    r"(?<!\w)([A-Z0-9_]*(?:PASSWORD|PASSWD|TOKEN|SECRET|API_KEY|PRIVATE_KEY|ACCESS_KEY))"
    r"[ \t]*(?:=[ \t]*|:[ \t]+)(\"[^\"\n]*\"[^\s`]*|'[^'\n]*'[^\s`]*|[^\s`]*)"
)

failed = False
for path in (*Path("docs").rglob("*"), *Path("infra").glob("*.example")):
    if path.is_symlink() or not path.is_file():
        continue
    data = path.read_bytes()
    if b"\0" in data:
        continue
    for number, line in enumerate(data.decode().splitlines(), 1):
        for name, value in assignment.findall(line):
            if value.startswith("#") and re.search(r"=\s+#", line):
                value = ""
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if value not in allowed:
                print(f"{path}:{number}: {name} має недозволене значення", file=sys.stderr)
                failed = True

sys.exit(int(failed))
