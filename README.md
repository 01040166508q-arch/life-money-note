# 생활머니노트 (life-money-note)

생활금융·세금·지원금 정보 블로그의 정적 사이트입니다. 외부 라이브러리·유료 서비스 없이
**Python 3 표준 라이브러리 + Pillow**만으로 빌드됩니다.

- 라이브: https://life-money-note.pages.dev (Cloudflare Pages)
- 미러: https://01040166508q-arch.github.io/life-money-note/

## 구조

```
config.json          사이트 이름·주소·애드센스 ID·카테고리
build.py             정적 사이트 생성기 (마크다운 → HTML)
content/posts/*.md   글 1편 = 파일 1개
content/pages/*.md   소개·문의·개인정보처리방침·이용약관
assets/              style.css, favicon
templates/           base / home / post / page / list / 404
dist/                빌드 결과 (커밋해 두면 배포가 바로 됩니다)
```

## 글 추가하는 법

1. `content/posts/`에 파일을 하나 만듭니다. 파일명이 URL이 됩니다.

```
---
title: 글 제목
slug: url-slug
description: 검색 결과에 나갈 1~2문장 요약
date: 2026-12-20
updated: 2026-12-20
category: tax          # tax | insurance | benefit | life
tags: [연말정산, 환급]
featured: false
source_note: "확인 기준일 2026년 12월 20일. 국세청 자료를 확인했습니다."
---

## 소제목

본문. **굵게**, [링크](https://example.com), 표, 목록, 체크리스트(`- [ ] 항목`)를 쓸 수 있습니다.
```

2. 빌드합니다.

```
python3 build.py
```

3. `dist/`까지 함께 커밋·푸시하면 1~2분 안에 배포됩니다.

빌드할 때 목록·카테고리·태그·사이트맵·RSS·OG 이미지가 전부 자동으로 다시 만들어집니다.

## 배포

- **Cloudflare Pages**: 저장소와 연결되어 있고, 빌드 명령 없이 **출력 디렉터리 `dist`** 를 그대로 배포합니다.
  (빌드 명령을 넣고 싶다면 `python3 build.py`, 출력 디렉터리 `dist`)
- **GitHub Pages**: 같은 저장소의 `gh-pages` 브랜치로 `dist` 내용을 올리면 미러로 동작합니다.

## 애드센스 승인 후 할 일

1. `config.json`의 `adsense.client`에 `ca-pub-...`, `slot_in_article`·`slot_bottom`에 광고 단위 번호를 넣습니다.
2. `dist/ads.txt`를 실제 광고 단위 한 줄로 바꿉니다.
   `google.com, pub-XXXXXXXXXXXXXXXX, DIRECT, f08c47fec0942fa0`
3. `python3 build.py` → 커밋·푸시.

`client`가 비어 있으면 광고 스크립트는 삽입되지 않고, 본문에는 "광고 영역" 자리표시자만 나옵니다.

## 애널리틱스

`config.json`의 `analytics.ga4_id`에 `G-XXXXXXXX`를 넣으면 모든 페이지에 GA4 스크립트가 들어갑니다.

## 0원 원칙

도메인·호스팅·API·이미지 모두 무료 경로만 사용합니다. OG 이미지는 Pillow로 로컬에서 생성하고,
외부 폰트·JS·CSS CDN을 쓰지 않습니다.
