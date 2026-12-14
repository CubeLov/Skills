#!/usr/bin/env python3
"""Check slide order and estimated speaking time. See references/production.md."""
import argparse
import posixpath
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

IDENT = r"[A-Za-z][A-Za-z0-9_-]*"
HEADER = re.compile(r"## +\[(" + IDENT + r")\] +(.+)")
TIME = re.compile(r"\s*·\s*(\d+)\s*(?:s|秒)\s*$", re.I)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def get_notes(path, budget):
    entries = []
    current = None
    appendix, fence = False, ""
    for n, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if fence:
            if re.fullmatch(re.escape(fence[0]) + "{%s,}" % len(fence), line):
                fence = ""
            continue
        block = re.match(r"^(`{3,}|~{3,})", line)
        if block:
            fence = block.group(1)
            continue
        if line.startswith("# "):
            if re.fullmatch(r"# +(附录|appendix)(?:\s.*)?", line, re.I):
                appendix = True
            current = None
            continue
        if re.match(r"^##\s", line):
            match = HEADER.fullmatch(line)
            require(match, f"讲稿第 {n} 行标题需要使用 ## [id] 标题")
            key, title = match.groups()
            timing = TIME.search(title)
            if timing:
                title = title[:timing.start()].strip()
            require(title, f"讲稿第 {n} 行缺少标题")
            current = dict(key=key, appendix=appendix, body=False,
                           seconds=int(timing[1]) if timing else None)
            entries.append(current)
        elif current and line and not line.startswith("<!--"):
            current["body"] = True
    require(not fence, "讲稿中有未关闭的代码块")
    require(entries, "没有找到讲稿页面")
    empty = [e["key"] for e in entries if not e["body"]]
    require(not empty, f"这些页缺少讲稿正文 {empty}")
    main = [e for e in entries if not e["appendix"]]
    require(main, "没有主讲页面")
    untimed = [e["key"] for e in main if e["seconds"] is None]
    total = sum(e["seconds"] or 0 for e in main)
    if budget is not None:
        require(budget > 0, "预算秒数需大于零")
        require(not untimed, f"这些主讲页缺少用时 {untimed}")
        require(total <= budget, f"主讲估计 {total} 秒，超出预算 {total-budget} 秒")
    timing_note = f"主讲估计 {total} 秒" if not untimed else f"{len(untimed)} 页未估时，无法核算总时长"
    print(f"主讲 {len(main)} 页，附录 {len(entries)-len(main)} 页。{timing_note}")
    return [e["key"] for e in entries]


def tex_order(path):
    source = path.read_text(encoding="utf-8-sig")
    source = re.sub(r"(?<!\\)%[^\n]*", "", source)
    # Explicit frames only. Frame overlays do not add logical slides.
    frames = re.finditer(
        r"\\begin\s*\{frame\}\s*(?:<[^>]*>\s*)?((?:\[[^\]]*\]\s*)*)", source)
    keys = []
    for n, frame in enumerate(frames, 1):
        label = re.search(r"(?:\[|,)\s*label\s*=\s*\{?(" + IDENT +
                          r")\}?\s*(?=,|\])", frame.group(1))
        require(label, f"第 {n} 个 frame 缺少可识别的 label")
        keys.append(label[1])
    return keys


class SlideParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.keys = []
        self.targets = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "data-goto" in attrs:
            self.targets.append(attrs["data-goto"] or "")
        if "data-slide-id" in attrs:
            key = attrs["data-slide-id"] or ""
            require(re.fullmatch(IDENT, key), f"无法识别 HTML 页标识 {key!r}")
            self.keys.append(key)


def rel_id(element):
    # Namespace URIs differ between Strict and Transitional documents.
    return next((v for k, v in element.attrib.items() if k.endswith("}id")), "")


def slide_rels(z, part):
    folder, name = posixpath.split(part)
    rels = posixpath.join(folder, "_rels", name + ".rels")
    if rels not in z.namelist():
        return {}
    return {
        rel.get("Id"): posixpath.normpath(posixpath.join(folder, rel.get("Target", ""))).lstrip("/")
        for rel in ET.fromstring(z.read(rels))
        if rel.get("Type", "").endswith("/slide") and rel.get("TargetMode") != "External"
    }


def pptx_info(path):
    jumps = []
    names = []
    with ZipFile(path) as z:
        part = "ppt/presentation.xml"
        manifest = ET.fromstring(z.read(part))
        rels = slide_rels(z, part)
        parts = [rels.get(rel_id(s)) for s in manifest.findall("./{*}sldIdLst/{*}sldId")]
        require(None not in parts, "PPTX 页面清单中的引用失效")
        unique(parts, "PPTX 页面清单")
        for i, source in enumerate(parts, 1):
            slide = ET.fromstring(z.read(source))
            canvas = slide.find("./{*}cSld")
            name = canvas.get("name", "") if canvas is not None else ""
            names.append(name[4:] if name.startswith("ltp:") else "")
            targets = slide_rels(z, source)
            for tag in ("hlinkClick", "hlinkHover", "hlinkMouseOver"):
                for link in slide.iterfind(".//{*}" + tag):
                    dest = targets.get(rel_id(link))
                    if dest is None and not link.get("action", "").startswith("ppaction://hlinksldjump"):
                        continue
                    require(dest in parts, f"PPTX 第 {i} 页的内部跳转目标失效")
                    jumps.append(f"{i}→{parts.index(dest)+1}")
    return names, jumps


def unique(keys, name):
    duplicates = [key for key, count in Counter(keys).items() if count > 1]
    require(not duplicates, f"{name}中重复使用的 ID {duplicates}")


def check(notes, deck, budget):
    expected = get_notes(notes, budget)
    unique(expected, "讲稿")
    ext = deck.suffix.lower()
    if ext == ".pptx":
        actual, jumps = pptx_info(deck)
        count = len(actual)
        require(count == len(expected), f"PPTX 有 {count} 页，讲稿有 {len(expected)} 页")
        print(f"PPTX 与讲稿均为 {count} 页。检测到 {len(jumps)} 个定向内部跳转。", " ".join(jumps))
        if not any(actual):
            print("未设置 ltp: 页面名称，请人工核对讲稿顺序和跳转语义。")
            return
        require(all(actual), "PPTX 只有部分页面设置了 ltp: 名称")
    elif ext == ".tex":
        actual = tex_order(deck)
    elif ext in {".html", ".htm"}:
        parser = SlideParser()
        parser.feed(deck.read_text(encoding="utf-8-sig"))
        parser.close()
        actual = parser.keys
        broken = sorted(set(parser.targets) - set(actual))
        require(not broken, f"HTML 缺少跳转目标 {broken}")
    else:
        raise ValueError("支持的演示格式为 .tex、.html 和 .pptx")
    require(actual, "未识别到带 ID 的显式页面，请按实际渲染结果核对")
    unique(actual, "演示源稿")
    missing = [s for s in actual if s not in expected]
    extra = [s for s in expected if s not in actual]
    require(not missing and not extra, f"讲稿缺页 {missing}，演示源稿缺页 {extra}")
    for i, (a, b) in enumerate(zip(expected, actual), 1):
        require(a == b, f"第 {i} 页次序不符，讲稿为 {a}，演示为 {b}")
    print(f"{len(actual)} 个逻辑页的 ID 与讲稿顺序一致。")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("notes", type=Path)
    cli.add_argument("deck", type=Path)
    cli.add_argument("--budget", type=int, help="主讲时长上限，单位为秒")
    args = cli.parse_args()
    try:
        check(args.notes, args.deck, args.budget)
    except (ValueError, OSError, BadZipFile, ET.ParseError, KeyError) as err:
        print(f"检查未通过。{err}", file=sys.stderr)
        sys.exit(1)
