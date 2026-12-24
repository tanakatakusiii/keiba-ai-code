"""
web/ の部品（index.html・css・pages・js）をつないで、1枚のページを組み立てる（build_site.py から使う）

つなぐ順番はファイル名の番号順。index.html の {{css}} {{pages}} {{js}} に入る
"""
import sys

from parts.paths import SITE

WEB = SITE / "web"
# 差し込み口。エディタが文法エラーと間違えないよう、コメントの形にしてある
MARKS = {"css": "/*{{css}}*/", "pages": "<!--{{pages}}-->", "js": "/*{{js}}*/"}


def assemble() -> str:
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for folder, mark in MARKS.items():
        if html.count(mark) != 1:
            sys.exit(f"止めました: web/index.html に {mark} の行が{'ありません' if mark not in html else '2つ以上あります'}。元に戻してください（サイトは前のままです）")
        files = sorted((WEB / folder).iterdir())
        html = html.replace(mark, "".join(f.read_text(encoding="utf-8") for f in files))
    return html
