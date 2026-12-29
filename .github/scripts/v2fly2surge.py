#!/usr/bin/env python3
"""把 v2fly/domain-list-community 的列表转换成 Surge RULE-SET。

用法: v2fly2surge.py <data 目录> <列表名> <输出文件> [附加规则文件]
"""
import re
import sys
from pathlib import Path

LINE = re.compile(r"^(?:(domain|full|keyword|regexp|include):)?(\S+)((?:\s+[@&]\S+)*)$")


def parse(data_dir: Path, name: str, want=(), skip=(), seen=None):
    seen = set() if seen is None else seen
    if name in seen:
        raise ValueError(f"循环引用: {name}")
    seen = seen | {name}
    rules = []
    for raw in (data_dir / name).read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        m = LINE.match(line)
        if not m:
            raise ValueError(f"{name}: 无法解析 {raw!r}")
        kind, value, tail = m.group(1) or "domain", m.group(2), m.group(3).split()
        attrs = {t[1:] for t in tail if t.startswith("@")}
        if kind == "include":
            inc_want = tuple(a for a in attrs if not a.startswith("-"))
            inc_skip = tuple(a[1:] for a in attrs if a.startswith("-"))
            rules += parse(data_dir, value, inc_want, inc_skip, seen)
            continue
        if all(a in attrs for a in want) and not any(a in attrs for a in skip):
            rules.append((kind, value.lower(), attrs))
    return rules


def affiliated(data_dir: Path, name: str):
    """收集其他文件中用 &name 挂靠到本列表的条目。"""
    rules = []
    for f in sorted(data_dir.iterdir()):
        if f.name == name:
            continue
        for raw in f.read_text(encoding="utf-8").splitlines():
            line = raw.split("#", 1)[0].strip()
            m = LINE.match(line) if line else None
            if m and m.group(1) != "include" and f"&{name}" in m.group(3).split():
                rules.append((m.group(1) or "domain", m.group(2).lower(), set()))
    return rules


def to_surge(rules):
    out, skipped = [], []
    for kind, value, _ in rules:
        if kind == "domain":
            out.append(f"DOMAIN-SUFFIX,{value}")
        elif kind == "full":
            out.append(f"DOMAIN,{value}")
        elif kind == "keyword":
            out.append(f"DOMAIN-KEYWORD,{value}")
        else:
            skipped.append(value)  # Surge 没有按主机名匹配的正则规则
    return sorted(set(out), key=lambda r: (r.split(",", 1)[0] != "DOMAIN-SUFFIX", r)), skipped


def main():
    data_dir, name, dst = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    extra = Path(sys.argv[4]) if len(sys.argv) > 4 else None
    rules, skipped = to_surge(parse(data_dir, name) + affiliated(data_dir, name))
    if not rules:
        sys.exit(f"{name} 转换结果为空，不写入")
    body = [
        f"# 由 v2fly/domain-list-community data/{name} 自动生成，请勿手改",
        "# 来源: https://github.com/v2fly/domain-list-community",
        *rules,
    ]
    if skipped:
        body.insert(2, f"# 跳过 regexp 规则 {len(skipped)} 条: " + " ".join(skipped))
    if extra and extra.exists():
        have = {r.lower() for r in rules}
        lines = [l for l in extra.read_text(encoding="utf-8").splitlines()
                 if l.strip() and (l.lstrip().startswith("#") or l.strip().lower() not in have)]
        body += ["", f"# 附加规则: {extra.name}", *lines]
    dst.write_text("\n".join(body) + "\n", encoding="utf-8")
    print(f"{dst}: {len(rules)} 条域名规则", f"，跳过 regexp {len(skipped)} 条" if skipped else "")


if __name__ == "__main__":
    main()
