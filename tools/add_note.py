#!/usr/bin/env python3
"""気づきノートに記事を1本追加し、トップの「最新の気づきノート」「最新3件」とsitemapを更新する。

使い方:
  python3 tools/add_note.py --tag コラム --title "タイトル" --body-file body.txt [--date 2026-11-28]
  python3 tools/add_note.py --refresh   # 記事は足さず、トップの最新3件だけ作り直す

body.txt は段落ごとに空行で区切ったプレーンテキスト（HTMLタグは書かない）。
"""
import argparse
import datetime as dt
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTES = ROOT / "notes.html"
INDEX = ROOT / "index.html"
SITEMAP = ROOT / "sitemap.xml"

TOP_MARK = "<!-- NOTES:TOP -->"
LATEST_START = "<!-- LATEST:START -->"
LATEST_END = "<!-- LATEST:END -->"
PICKUP_START = "<!-- PICKUP:START -->"
PICKUP_END = "<!-- PICKUP:END -->"
ENTRY_RE = re.compile(r"<!-- ENTRY:START -->(.*?)<!-- ENTRY:END -->", re.S)
LATEST_COUNT = 3
EXCERPT_LEN = 90


def today_jst():
    return (dt.datetime.utcnow() + dt.timedelta(hours=9)).date()


def build_entry(entry_id, date, tag, title, paragraphs):
    ps = "\n".join(f"        <p>{html.escape(p)}</p>" for p in paragraphs)
    return (
        "      <!-- ENTRY:START -->\n"
        f'      <li class="entry" id="{entry_id}">\n'
        '        <div class="entry-meta">\n'
        f'          <span class="entry-date">{date:%Y.%m.%d}</span>\n'
        f'          <span class="entry-tag">{html.escape(tag)}</span>\n'
        "        </div>\n"
        f"        <h3>{html.escape(title)}</h3>\n"
        f"{ps}\n"
        "      </li>\n"
        "      <!-- ENTRY:END -->\n"
    )


def parse_entries(notes_html):
    out = []
    for block in ENTRY_RE.findall(notes_html):
        eid = re.search(r'id="([^"]+)"', block).group(1)
        date = re.search(r'class="entry-date">([^<]+)<', block).group(1)
        tag = re.search(r'class="entry-tag">([^<]+)<', block).group(1)
        title = re.search(r"<h3>(.*?)</h3>", block, re.S).group(1).strip()
        paras = re.findall(r"<p>(.*?)</p>", block, re.S)
        text = html.unescape(re.sub(r"<[^>]+>", "", " ".join(paras))).strip()
        out.append(dict(id=eid, date=date, tag=tag, title=title, text=text))
    return out


def replace_block(src, start, end, body):
    if start not in src or end not in src:
        sys.exit(f"index.html に {start} の目印が見つかりません")
    pre, rest = src.split(start, 1)
    _, post = rest.split(end, 1)
    return pre + start + "\n" + body + "  " + end + post


def build_pickup(e):
    return (
        f'  <a class="pickup" href="/notes#{e["id"]}">\n'
        '    <span class="pickup-label">最新の気づきノート</span>\n'
        f'    <span class="pickup-meta">{e["date"]} ・ {e["tag"]}</span>\n'
        f'    <span class="pickup-title">{e["title"]}</span>\n'
        '    <span class="pickup-go" aria-hidden="true">→</span>\n'
        "  </a>\n"
    )


def refresh_index(entries):
    items = []
    for e in entries[:LATEST_COUNT]:
        ex = e["text"]
        if len(ex) > EXCERPT_LEN:
            ex = ex[:EXCERPT_LEN].rstrip() + "…"
        items.append(
            '      <li class="entry">\n'
            '        <div class="entry-meta">\n'
            f'          <span class="entry-date">{e["date"]}</span>\n'
            f'          <span class="entry-tag">{e["tag"]}</span>\n'
            "        </div>\n"
            f'        <h3><a href="/notes#{e["id"]}">{e["title"]}</a></h3>\n'
            f"        <p>{html.escape(ex)}</p>\n"
            "      </li>\n"
        )
    src = INDEX.read_text(encoding="utf-8")
    src = replace_block(src, LATEST_START, LATEST_END, "".join(items) + "    ")
    if entries:
        src = replace_block(src, PICKUP_START, PICKUP_END, build_pickup(entries[0]))
    INDEX.write_text(src, encoding="utf-8")


def touch_sitemap(date):
    src = SITEMAP.read_text(encoding="utf-8")
    for loc in ("https://grainworks-ten.vercel.app/", "https://grainworks-ten.vercel.app/notes"):
        src = re.sub(
            rf"(<loc>{re.escape(loc)}</loc><lastmod>)[^<]+(</lastmod>)",
            rf"\g<1>{date:%Y-%m-%d}\g<2>",
            src,
        )
    SITEMAP.write_text(src, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--tag")
    ap.add_argument("--title")
    ap.add_argument("--body-file")
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()

    notes = NOTES.read_text(encoding="utf-8")

    if not a.refresh:
        if not (a.tag and a.title and a.body_file):
            sys.exit("--tag, --title, --body-file が必要です")
        date = dt.date.fromisoformat(a.date) if a.date else today_jst()
        body = Path(a.body_file).read_text(encoding="utf-8").strip()
        paragraphs = [re.sub(r"\s*\n\s*", "", p).strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
        if not paragraphs:
            sys.exit("本文が空です")
        base = f"n-{date:%Y%m%d}"
        entry_id, n = base, 2
        while f'id="{entry_id}"' in notes:
            entry_id, n = f"{base}-{n}", n + 1
        if TOP_MARK not in notes:
            sys.exit("notes.html に NOTES:TOP の目印が見つかりません")
        notes = notes.replace(TOP_MARK, TOP_MARK + "\n" + build_entry(entry_id, date, a.tag, a.title, paragraphs), 1)
        NOTES.write_text(notes, encoding="utf-8")
        touch_sitemap(date)
        print(f"追加しました: {entry_id} {a.title}")

    refresh_index(parse_entries(notes))
    print("トップの最新記事を更新しました")


if __name__ == "__main__":
    main()
