#!/usr/bin/env python3
"""발행용 txt → 사이트 글 파일(_posts/<날짜>-<이름>.html) 변환기

기존 발행 파이프라인(scripts/txt-to-html.py)과 같은 규칙으로 본문을 만들고,
사이트가 읽는 front matter를 앞에 붙인다.

    python3 tools/txt2post.py blog-posts/daily/2026-12-17-유기질비료.txt \
        --thumbnail assets/images/2026-12-17-yugijilbiryo.jpg

그다음 저장소 루트에서 `python3 build.py` 를 실행하면 홈·태그·피드가 갱신된다.

규칙
- 첫 줄이 "쿠팡 파트너스" 안내문이면 본문 맨 앞 대가성 문구로 들어간다.
- 둘째 줄이 제목.
- "숫자. ..." 줄은 <h2>, "· " 줄은 목록, "1) " 줄은 상품 목록(링크에 sponsored/nofollow/noopener).
- 마지막 해시태그 줄은 태그로만 쓰고 본문에서는 뺀다.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CONVERTER = os.path.join(HERE, "txt_to_html.py")


def load_converter():
    if not os.path.exists(CONVERTER):
        sys.exit(f"변환기를 찾을 수 없습니다: {CONVERTER}")
    spec = importlib.util.spec_from_file_location("txt_to_html", CONVERTER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore
    return mod


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", help="발행용 txt 경로")
    ap.add_argument("--thumbnail", default="", help="썸네일 경로(저장소 기준 상대 경로)")
    ap.add_argument("--slug", default="", help="URL 슬러그(기본: 파일명)")
    ap.add_argument("--description", default="", help="검색·공유용 요약(기본: 첫 문단)")
    ap.add_argument("--date", default="", help="발행일 YYYY-MM-DD(기본: 파일명 앞 날짜)")
    ap.add_argument("--out", default="", help="출력 경로(기본: _posts/<파일명>.html)")
    args = ap.parse_args()

    conv = load_converter()
    with open(args.src, encoding="utf-8") as f:
        lines = f.read().splitlines()
    title, body, tags, disclosure, markers = conv.build(lines)
    if markers:
        print("주의: 다음 메모를 본문에서 뺐습니다: " + " / ".join(markers[:5]), file=sys.stderr)

    base = os.path.basename(args.src)
    m = re.match(r"^(\d{4}-\d{2}-\d{2})-(.+)$", os.path.splitext(base)[0])
    date = args.date or (m.group(1) if m else "")
    name = m.group(2) if m else os.path.splitext(base)[0]
    if not date:
        sys.exit("발행일을 알 수 없습니다. --date YYYY-MM-DD 로 지정하세요.")
    slug = args.slug or f"{date}-{name}"

    desc = args.description
    if not desc:
        first = re.search(r"<p[^>]*>(.*?)</p>", body, re.S)
        text = re.sub(r"<[^>]+>", "", first.group(1)) if first else ""
        desc = re.sub(r"\s+", " ", text).strip()
        desc = desc[:140] + ("…" if len(desc) > 140 else "")

    fm = ["---", f"title: {title}", f"date: {date}", f"slug: {slug}", f"description: {desc}"]
    if args.thumbnail:
        fm.append(f"thumbnail: {args.thumbnail}")
    if tags:
        fm.append("tags:")
        fm += [f"  - {t}" for t in tags]
    if disclosure:
        fm.append(f"disclosure: {disclosure}")
    fm.append("---")
    fm.append("")

    out = args.out or os.path.join(ROOT, "_posts", f"{slug}.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(fm) + "\n" + body + "\n")
    print(f"글 파일 생성: {out}")
    print(f"제목: {title}")
    print(f"태그 {len(tags)}개 · 이제 `python3 build.py` 실행")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
