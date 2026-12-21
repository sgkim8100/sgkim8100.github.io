#!/usr/bin/env python3
"""블로그 발행용 txt → WordPress HTML 변환기

이 사용자의 글쓰기 형식(네이버 블로그 발행용 txt)을 그대로 받아서
WordPress 글 본문 HTML과 제목/태그를 뽑아낸다.

형식 규칙
- 첫 줄이 "이 게시물은 쿠팡 파트너스 ..." 이면 맨 위 공개 문구(작은 글씨)로 넣는다.
- 그 다음 첫 줄이 제목.
- "숫자. 제목" 줄은 <h2>. 단, 바로 다음 줄(빈 줄 없이)에 설명이 이어지면
  번호 매긴 상품 목록(<ol>)으로 보고 설명을 같은 항목에 붙인다.
- "· " 또는 "- " 로 시작하는 줄은 <ul> 목록.
  두 칸 들여쓴 후속 줄은 <br />로 이어 붙이고, 바로 다음 줄이 URL이면 링크로,
  " — " 앞부분을 링크 문구로 쓴다.
- "1) " 처럼 숫자+괄호로 시작하는 줄은 <ol> 목록.
- 목록 줄 바로 다음 줄이 URL 하나뿐이면 그 목록 항목을 링크로 만든다
  (링크 문구 = " — " 앞부분).
- "#해시태그" 로만 이루어진 줄은 태그로 뽑고 본문에서는 뺀다.
- 나머지 줄은 문단.

사용법:
    python3 scripts/txt-to-html.py blog-posts/글.txt [--out blog-posts/글.html] [--json]
출력(파일):
    <out>.html  (본문)
    <out>.meta.json  {"title":..., "tags":[...], "disclosure":...}
"""
import argparse
import html
import json
import os
import re
import sys

URL_RE = re.compile(r"^https?://\S+$")
BULLET_PREFIXES = ("· ", "- ")
H2_RE = re.compile(r"^(\d+\.\s|##\s)")
# 
OL_RE = re.compile(r"^\d+\)\s")
TAG_LINE_RE = re.compile(r"^(#[^\s#]+)(\s+#[^\s#]+)*$")
DISCLOSURE_HINT = "쿠팡 파트너스"
# 소제목으로 쓰는 짧은 낱말 (이 사용자의 글에서 자주 나오는 것들)
SECTION_WORDS = {"마무리", "마치며", "정리", "요약", "들어가며", "참고", "끝으로"}


def esc(t):
    return html.escape(t, quote=False)


def build(lines, allow_markers=False):
    lines = [l.rstrip() for l in lines]
    i = 0
    n = len(lines)

    disclosure = None
    title = None
    tags = []
    markers = []

    # "[제목 후보 ...]" 블록은 발행 전에 고르고 지우는 메모이므로 통째로 건너뛴다
    start = None
    for k, l in enumerate(lines):
        if l.strip().startswith("[제목 후보"):
            start = k
            break
    if start is not None:
        for k in range(start, n):
            if lines[k].strip().startswith("[본문 시작"):
                i = k + 1
                break
        else:
            i = n

    # 앞쪽 빈 줄 건너뛰기
    while i < n and not lines[i].strip():
        i += 1

    if i < n and DISCLOSURE_HINT in lines[i]:
        disclosure = lines[i].strip()
        i += 1
        while i < n and not lines[i].strip():
            i += 1

    if i < n:
        title = lines[i].strip()
        i += 1

    # 뒤쪽 해시태그 줄
    body_lines = lines[i:]
    for idx in range(len(body_lines) - 1, -1, -1):
        s = body_lines[idx].strip()
        if not s:
            continue
        if TAG_LINE_RE.match(s):
            tags = re.findall(r"#([^\s#]+)", s)
            body_lines = body_lines[:idx]
        break

    # 대괄호로 감싼 작성자용 메모([대표님 경험: ...], [발행 전 지울 것 ...] 등)는
    # 본문에 들어가면 안 되므로 발견하면 기본적으로 중단한다.
    kept = []
    for l in body_lines:
        s = l.strip()
        if s in ("[본문 시작]", "[해시태그]"):
            continue  # 구조 표시줄은 조용히 뺀다
        if s.startswith("[") and s.endswith("]"):
            markers.append(s)
            continue
        kept.append(l)
    if markers and not allow_markers:
        raise SystemExit(
            "발행 전에 지워야 할 메모가 남아 있습니다(고치고 다시 실행하세요):\n  "
            + "\n  ".join(markers[:10])
        )
    body_lines = kept

    out = []
    if disclosure:
        out.append(f'<p class="coupang-disclosure"><em>{esc(disclosure)}</em></p>')

    i = 0
    m = len(body_lines)
    while i < m:
        raw = body_lines[i]
        line = raw.strip()

        if not line:
            i += 1
            continue

        # "1. 상품명" 줄 바로 다음 줄(빈 줄 없이)에 설명이 이어지면 번호 목록으로 본다.
        # (기존 형식의 "1. 소제목"은 다음 줄이 빈 줄이므로 그대로 <h2>로 남는다.)
        NITEM_RE = re.compile(r"^\d+\.\s")
        if (
            NITEM_RE.match(line)
            and i + 1 < m
            and body_lines[i + 1].strip()
            and not NITEM_RE.match(body_lines[i + 1].strip())
        ):
            items = []
            while i < m and NITEM_RE.match(body_lines[i].strip()):
                text = NITEM_RE.sub("", body_lines[i].strip(), count=1).strip()
                link = None
                extras = []
                i += 1
                while (
                    i < m
                    and body_lines[i].strip()
                    and not NITEM_RE.match(body_lines[i].strip())
                    and not URL_RE.match(body_lines[i].strip())
                ):
                    extras.append(body_lines[i].strip())
                    i += 1
                if i < m and URL_RE.match(body_lines[i].strip()):
                    link = body_lines[i].strip()
                    i += 1
                items.append((text, link, extras))
                j = i
                while j < m and not body_lines[j].strip():
                    j += 1
                if (
                    j < m
                    and NITEM_RE.match(body_lines[j].strip())
                    and j + 1 < m
                    and body_lines[j + 1].strip()
                    and not NITEM_RE.match(body_lines[j + 1].strip())
                ):
                    i = j
                else:
                    break
            out.append("<ol>")
            for text, link, extras in items:
                if link:
                    inner = (
                        f'<a href="{html.escape(link)}" target="_blank" '
                        f'rel="sponsored nofollow noopener">{esc(text)}</a>'
                    )
                else:
                    inner = esc(text)
                if extras:
                    inner += "".join("<br />" + esc(x) for x in extras)
                out.append(f"<li>{inner}</li>")
            out.append("</ol>")
            continue

        if H2_RE.match(line) or line in SECTION_WORDS:
            out.append(f"<h2>{esc(H2_RE.sub('', line, count=1) if line.startswith('## ') else line)}</h2>")
            i += 1
            continue

        if line.startswith(BULLET_PREFIXES):
            items = []
            while i < m:
                cur = body_lines[i].strip()
                if not cur:
                    # 목록 사이 빈 줄: 다음 줄도 목록이면 같은 목록으로 본다
                    j = i + 1
                    while j < m and not body_lines[j].strip():
                        j += 1
                    if j < m and body_lines[j].strip().startswith(BULLET_PREFIXES):
                        i = j
                        continue
                    break
                if not cur.startswith(BULLET_PREFIXES):
                    break
                text = cur[2:].strip()
                link = None
                extras = []
                i += 1
                # 들여쓴 설명 줄(두 칸 이상)은 이 목록 항목에 이어지는 줄로 본다
                while (
                    i < m
                    and body_lines[i].startswith("  ")
                    and not body_lines[i].strip().startswith(BULLET_PREFIXES)
                    and not URL_RE.match(body_lines[i].strip())
                ):
                    extras.append(body_lines[i].strip())
                    i += 1
                if i < m and URL_RE.match(body_lines[i].strip()):
                    link = body_lines[i].strip()
                    i += 1
                items.append((text, link, extras))
            out.append("<ul>")
            for text, link, extras in items:
                if link:
                    head, sep, tail = text.partition(" — ")
                    anchor = (
                        f'<a href="{html.escape(link)}" target="_blank" '
                        f'rel="sponsored nofollow noopener">{esc(head)}</a>'
                    )
                    inner = anchor + (esc(sep + tail) if sep else "")
                else:
                    inner = esc(text)
                if extras:
                    inner += "".join("<br />" + esc(x) for x in extras)
                out.append(f"<li>{inner}</li>")
            out.append("</ul>")
            continue

        if OL_RE.match(line):
            items = []
            while i < m and OL_RE.match(body_lines[i].strip()):
                text = OL_RE.sub("", body_lines[i].strip(), count=1).strip()
                link = None
                extras = []
                i += 1
                # "- 확인가: ..." "- 특징: ..." 처럼 번호 항목 바로 뒤에 오는
                # 하이픈·들여쓰기 줄은 그 항목에 이어 붙인다.
                # "- 링크: https://..." 는 항목 제목(상품명)에 거는 링크로 쓴다.
                while (
                    i < m
                    and (body_lines[i].startswith("  ") or body_lines[i].strip().startswith("- "))
                    and not URL_RE.match(body_lines[i].strip())
                    and not OL_RE.match(body_lines[i].strip())
                ):
                    sub = body_lines[i].strip()
                    if sub.startswith("- "):
                        sub = sub[2:].strip()
                    mlink = re.match(r"^링크\s*:\s*(https?://\S+)$", sub)
                    if mlink:
                        link = mlink.group(1)
                    else:
                        extras.append(sub)
                    i += 1
                if i < m and URL_RE.match(body_lines[i].strip()):
                    link = link or body_lines[i].strip()
                    i += 1
                items.append((text, link, extras))
                # 목록 항목 사이 빈 줄: 다음 줄도 번호 목록이면 같은 목록으로 본다
                j = i
                while j < m and not body_lines[j].strip():
                    j += 1
                if j < m and OL_RE.match(body_lines[j].strip()):
                    i = j
                else:
                    break
            out.append("<ol>")
            for text, link, extras in items:
                if link:
                    inner = (
                        f'<a href="{html.escape(link)}" target="_blank" '
                        f'rel="sponsored nofollow noopener">{esc(text)}</a>'
                    )
                else:
                    inner = esc(text)
                if extras:
                    inner += "".join("<br />" + esc(x) for x in extras)
                out.append(f"<li>{inner}</li>")
            out.append("</ol>")
            continue

        # 그냥 문단 (연속된 일반 줄은 한 문단으로 합친다)
        para = [line]
        i += 1
        while i < m:
            nxt = body_lines[i].strip()
            if (
                not nxt
                or H2_RE.match(nxt)
                or nxt in SECTION_WORDS
                or nxt.startswith(BULLET_PREFIXES)
                or OL_RE.match(nxt)
                or URL_RE.match(nxt)
            ):
                break
            para.append(nxt)
            i += 1
        out.append("<p>" + esc(" ".join(para)) + "</p>")

    return title, "\n".join(out), tags, disclosure, markers


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--out")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--allow-markers", action="store_true",
                    help="[대표님 경험: ...] 같은 작성자 메모를 지우고 강행")
    args = ap.parse_args()

    with open(args.src, encoding="utf-8") as f:
        lines = f.read().splitlines()

    title, body, tags, disclosure, markers = build(lines, args.allow_markers)

    if args.json:
        print(json.dumps({"title": title, "tags": tags, "html": body}, ensure_ascii=False, indent=2))
        return

    base = args.out or os.path.splitext(args.src)[0]
    base = re.sub(r"\.html$", "", base)
    with open(base + ".html", "w", encoding="utf-8") as f:
        f.write(body + "\n")
    with open(base + ".meta.json", "w", encoding="utf-8") as f:
        json.dump({"title": title, "tags": tags, "disclosure": disclosure}, f, ensure_ascii=False, indent=2)
    if markers:
        print("주의: 다음 메모를 본문에서 뺐습니다: " + " / ".join(markers[:5]), file=sys.stderr)
    print(json.dumps({"html": base + ".html", "meta": base + ".meta.json", "title": title,
                      "tags": len(tags)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
