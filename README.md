# 청운회 살림노트

강화도 밭에서 쓰는 농자재·살림 기록 블로그입니다.
GitHub Pages로 공개되며 주소는 **https://sgkim8100.github.io/** 입니다.

빌드 도구 없이 파이썬 스크립트 하나로 정적 사이트를 만듭니다(Jekyll 미사용, `.nojekyll` 있음).

## 글 올리는 방법 (3단계)

1. **글 파일 추가** — `_posts/` 에 `YYYY-MM-DD-이름.html` (또는 `.md`) 파일을 넣습니다.
   발행용 txt 초안이 있으면 변환기로 만듭니다.

   ```bash
   python3 tools/txt2post.py ../blog-posts/daily/2026-12-17-유기질비료.txt \
       --thumbnail assets/images/2026-12-17-yugijilbiryo.jpg
   ```

2. **빌드** — 저장소 루트에서 한 번 실행하면 홈 목록·글 상세·태그 목록·RSS·sitemap이 모두 다시 만들어집니다.

   ```bash
   python3 build.py
   ```

3. **커밋·푸시**

   ```bash
   git add -A && git commit -m "글: 유기질비료 20kg 고르는 법" && git push
   ```

푸시하고 1~2분 뒤 https://sgkim8100.github.io/ 에 반영됩니다.

## 글 파일 형식

front matter(머리말) + 본문 HTML(또는 마크다운)입니다.

```html
---
title: 겨울에 사두는 유기질비료 — 20kg 봉지, 원료·부숙도·단위 고르는 법
date: 2026-12-17
slug: 2026-12-17-유기질비료          # 주소: /posts/<slug>/
description: 검색·공유에 쓰이는 한 줄 요약
thumbnail: assets/images/2026-12-17-yugijilbiryo.jpg
tags:
  - 유기질비료
  - 유박비료
disclosure: 이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.
---

<p>본문…</p>
```

- `date` 를 비우면 파일명 앞 날짜(YYYY-MM-DD)를 씁니다. `slug` 를 비우면 파일명 그대로(확장자 제외)가 주소가 됩니다. 예: `2026-12-17-유기질비료.html` → `/posts/2026-12-17-유기질비료/`
- `description` 을 비우면 본문 첫 문단에서 자동으로 뽑습니다.
- `disclosure` 는 제목 아래 알림 상자로 나옵니다. (본문 맨 앞에 대가성 문구를 직접 넣었다면 생략해도 됩니다.)
- 글 순서는 `date` 최신순입니다. 홈은 한 쪽에 10편씩 나뉘고 `/page/2/` 처럼 이어집니다.

## 썸네일 규칙

- 위치: `assets/images/YYYY-MM-DD-영문이름.jpg`
- 크기: **가로 1400px**, 세로는 원본 비율, **300KB 이하** JPEG
- 만드는 법:

  ```bash
  python3 - <<'EOF'
  from PIL import Image
  im = Image.open("원본.png").convert("RGB")
  w = 1400; h = round(im.height * w / im.width)
  im.resize((w, h), Image.LANCZOS).save("assets/images/YYYY-MM-DD-이름.jpg", "JPEG", quality=82, optimize=True, progressive=True)
  EOF
  ```

- 썸네일은 목록 카드, 글 상단, `og:image`(공유 미리보기)에 함께 쓰입니다. 없으면 기본 이미지(`assets/images/og-default.jpg`)가 나갑니다.

## 제휴 링크 규칙

`link.coupang.com` 링크는 빌드할 때 자동으로 `target="_blank" rel="sponsored nofollow noopener"` 가 붙습니다.
본문에 대가성 문구를 빠뜨리지 마세요.

## 고정 페이지

`_pages/` 에 있습니다. `about`(소개) · `contact`(문의) · `privacy`(개인정보처리방침).
파일을 추가하면 `/파일이름/` 주소로 페이지가 생기고, `order` 값이 작을수록 앞에 옵니다.

## 공유용 독립 페이지

`yearend/index.html` 은 build.py가 만들지 않고 저장소에 직접 두는 독립 페이지입니다(인라인 CSS, 외부 라이브러리 없음). 주소는 `/yearend/`.
홈 목록의 안내 상자와 `sitemap.xml`의 주소는 `build.py`의 `EXTRA_PAGES`와 첫 쪽 프로모션 상자에서 나옵니다.

## 폴더 구조

```
_posts/            글 원본 (여기에 파일 하나 = 글 하나)
_pages/            고정 페이지
assets/style.css   스타일
assets/images/     썸네일·기본 이미지
yearend/           공유용 독립 페이지 (연말 홈데코 5종 모음, 인라인 CSS)
build.py           사이트 생성기 (출력: index.html, posts/, tags/, feed.xml, sitemap.xml, robots.txt)
tools/txt2post.py  발행용 txt → 글 파일 변환기
```

## 알아 둘 것

- `build.py` 가 만드는 출력물(`index.html`, `posts/`, `tags/`, `page/`, `feed.xml`, `sitemap.xml`, `robots.txt`)은 커밋에 포함합니다. Pages가 그대로 서빙하기 때문입니다.
- `_posts/`, `_pages/` 를 지우면 다음 빌드에서 해당 글이 사라집니다.
- 라이선스: 이 저장소의 글과 이미지는 청운(김성길)의 것이며, 무단 전재를 허락하지 않습니다.
