# 매일 트렌드·뉴스 대시보드 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 매일 아침 자동으로 마케팅·인플루언서/종합/연예 소식을 수집·요약해 웹 대시보드로 띄우고 헤드라인 이메일을 보내는 무인 파이프라인을 만든다.

**Architecture:** 순수 파이썬 배치 파이프라인(수집 → 본문 추출 → 요약 → 렌더 → 메일). GitHub Actions cron이 매일 아침 KST에 실행하고, 결과 HTML을 GitHub Pages로 게시하며 같은 실행에서 Gmail SMTP로 메일을 보낸다. 네트워크·외부 API(피드/HTTP/Claude/SMTP)는 모두 주입 가능한 함수 인자로 두어 테스트에서 가짜로 대체한다.

**Tech Stack:** Python 3.11+, `feedparser`, `httpx`, `trafilatura`(본문 추출), `anthropic`(Claude Haiku), `jinja2`, 표준 `smtplib`/`email`, `PyYAML`, `pytest`. 호스팅/스케줄: GitHub Actions + GitHub Pages.

**Spec:** `C:\project\news\docs\2026-12-31-news-dashboard-design.md`

## Global Constraints

- 국내·한국어 소식 중심. 요약·UI 문구는 한국어.
- 매일 1회 **무인 자동 실행** — 사용자 개입 없이 완주해야 한다.
- 요약은 **원문 본문 기반 2~3줄**. 본문 수집 실패 시 RSS 요약문으로 폴백하고 해당 항목에 "요약 근거 제한" 표시(`summary_limited=True`).
- 메일: 발송 `goddnsska777@gmail.com`(Gmail SMTP + 앱 비밀번호) → 수신 `oh_noeg@mindrepublic.co.kr`.
- 섹션 3개: `marketing`(마케팅·인플루언서) / `news`(종합 뉴스) / `entertainment`(연예). 섹션별 기본 **5~7건**, 최근 **24시간** 기준.
- 요약 모델: **Claude Haiku** (`claude-haiku-4-5-20251001`).
- 기준 시각은 **KST(Asia/Seoul)**. 발송 기본 07:00 KST(설정값).
- 무료 티어(GitHub Actions + Pages) 범위에서 동작.
- 시크릿: `ANTHROPIC_API_KEY`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`.
- **비목표**: 할 일/일정 관리, 실시간·장중 갱신, 로그인/다중 사용자 — 만들지 않는다.

## Review Focus

- **잘못된/깨진 피드 XML**: 소스 하나가 malformed XML이나 HTTP 오류를 내도 그 소스만 실패 처리(SourceStatus.ok=False)하고 나머지는 정상 수집되어야 한다 → Task 2.
- **본문 수집 실패(타임아웃/유료벽/빈 본문)**: 추출이 실패하면 예외 없이 `None`을 돌려주고 호출부가 RSS 요약문으로 폴백, `summary_limited=True` → Task 3.
- **Claude API 오류/레이트리밋**: 한 항목 요약이 실패해도 그 항목은 RSS 요약문으로 남고 `summary_limited=True`, 파이프라인은 계속 → Task 4.
- **섹션 전체가 0건**: 어떤 섹션에 24시간 내 항목이 하나도 없으면 대시보드·메일에 "오늘 수집된 소식이 없습니다"를 명시(빈칸/섹션 누락 금지) → Task 5, Task 6.
- **타임존**: "최근 24시간" 필터와 표시 시각은 UTC가 아닌 KST로 계산해야 한다(아니면 항목이 잘못 걸러짐) → Task 2.

---

### Task 1: 프로젝트 골격 · 데이터 모델 · 설정 로딩

**Files:**
- Create: `requirements.txt`, `src/__init__.py`, `src/models.py`, `src/config.py`, `sources.yaml`, `config.yaml`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces:
  - `@dataclass Item(title:str, url:str, source:str, section:str, published:datetime|None, raw_summary:str, body:str|None=None, summary:str|None=None, summary_limited:bool=False)`
  - `@dataclass SourceStatus(name:str, section:str, ok:bool, item_count:int, error:str|None=None)`
  - `@dataclass Section(key:str, title:str, items:list[Item])`
  - `@dataclass Digest(generated_at:datetime, sections:list[Section], source_statuses:list[SourceStatus])`
  - `load_sources(path:str) -> dict[str, list[dict]]` — 섹션키 → `[{name, url}]` 목록
  - `load_config(path:str) -> dict` — `items_per_section`, `recipient`, `send_hour_kst`, `dashboard_url`, `section_titles`

- [ ] **Step 1: 실패 테스트 작성** — `tests/test_config.py`
  - `test_load_sources_groups_by_section`: 3개 섹션키(`marketing`,`news`,`entertainment`)가 있고 각 값이 `name`/`url` 키를 가진 리스트.
  - `test_load_config_has_defaults`: `items_per_section`(기본 6), `recipient == "oh_noeg@mindrepublic.co.kr"`, `send_hour_kst == 7` 반환.
- [ ] **Step 2: 테스트 실패 확인** — Run: `pytest tests/test_config.py -v` · Expected: FAIL (import error)
- [ ] **Step 3: 구현** — `src/models.py`에 위 dataclass들, `src/config.py`에 `load_sources`/`load_config`(PyYAML). `sources.yaml`에 Task 6 소스 초안(아래 참고)과 `config.yaml`에 기본값 작성. `requirements.txt`에 스택 명시.
- [ ] **Step 4: 통과 확인** — Run: `pytest tests/test_config.py -v` · Expected: PASS
- [ ] **Step 5: 커밋** — `git add -A && git commit -m "feat: project scaffold, data models, config loading"`

`sources.yaml` 초안(운영하며 가감, 실제 RSS URL은 빌더가 확인):
```yaml
marketing:      # 캐릿, 모비인사이드, 오픈애즈, 아웃스탠딩, 더피알, 트렌드라이트 등
news:           # 연합뉴스, 주요 일간지 RSS, 네이버 뉴스 주요
entertainment:  # 연합뉴스 연예, 주요 연예/스포츠 매체 연예면
```

---

### Task 2: 수집 (RSS 파싱 · 24h 필터 · 중복제거 · 상위 N)

**Files:**
- Create: `src/collect.py`
- Test: `tests/test_collect.py` (+ `tests/fixtures/feed_ok.xml`, `feed_broken.xml`)

**Interfaces:**
- Consumes: `Item`, `SourceStatus` (Task 1)
- Produces: `collect_section(sources:list[dict], section:str, now_kst:datetime, limit:int, fetch:Callable[[str],str]) -> tuple[list[Item], list[SourceStatus]]` — `fetch`는 URL을 받아 피드 본문 문자열을 돌려주는 주입 함수(테스트에서 fixture 반환, 운영에선 httpx).

- [ ] **Step 1: 실패 테스트 작성** — `tests/test_collect.py` (`fetch`를 fixture 반환 가짜로 주입)
  - `test_parses_items_within_24h`: fixture 피드에서 `now_kst` 기준 24시간 내 항목만 `Item`으로 반환, `published`가 KST tz-aware.
  - `test_drops_older_than_24h`: 25시간 전 항목 제외.
  - `test_dedup_by_url`: 동일 URL 중복 1건으로.
  - `test_respects_limit`: `limit=6`이면 최대 6건.
  - `test_broken_feed_marks_source_failed`: `feed_broken.xml`(깨진 XML) 소스는 예외 없이 `SourceStatus.ok=False, error!=None`, 다른 소스 항목은 정상 반환. *(Review Focus: 깨진 피드)*
  - `test_fetch_exception_marks_source_failed`: `fetch`가 예외를 던지는 소스도 ok=False 처리, 나머지 진행.
- [ ] **Step 2: 실패 확인** — Run: `pytest tests/test_collect.py -v` · Expected: FAIL
- [ ] **Step 3: 구현** — `feedparser`로 파싱. 각 소스를 `try/except`로 감싸 실패해도 다음 소스 진행. 발행시각을 KST로 변환해 `now_kst - 24h` 이후만 통과. URL 기준 dedup, 발행 최신순 정렬 후 `limit` 슬라이스. 소스별 `SourceStatus` 생성.
- [ ] **Step 4: 통과 확인** — Run: `pytest tests/test_collect.py -v` · Expected: PASS
- [ ] **Step 5: 커밋** — `git commit -m "feat: feed collection with 24h filter, dedup, per-source status"`

---

### Task 3: 본문 추출 (fetch + readability + 폴백)

**Files:**
- Create: `src/extract.py`
- Test: `tests/test_extract.py` (+ `tests/fixtures/article.html`)

**Interfaces:**
- Produces: `extract_body(url:str, fetch:Callable[[str],str]) -> str|None` — 본문 텍스트, 실패 시 `None`.

- [ ] **Step 1: 실패 테스트 작성** — `tests/test_extract.py`
  - `test_extracts_main_text_from_html`: `article.html`(기사 + 메뉴/광고 보일러플레이트)에서 본문 핵심 문장 포함, 메뉴 텍스트는 제외.
  - `test_returns_none_on_fetch_failure`: `fetch`가 예외/타임아웃이면 `None`(예외 전파 금지). *(Review Focus: 본문 수집 실패)*
  - `test_returns_none_on_empty_body`: 본문 추출 결과가 비면(유료벽 등) `None`.
- [ ] **Step 2: 실패 확인** — Run: `pytest tests/test_extract.py -v` · Expected: FAIL
- [ ] **Step 3: 구현** — `trafilatura.extract`로 본문 추출. `fetch` 호출을 `try/except`로 감싸 실패 시 `None`. 추출 결과가 공백/`None`이면 `None`.
- [ ] **Step 4: 통과 확인** — Run: `pytest tests/test_extract.py -v` · Expected: PASS
- [ ] **Step 5: 커밋** — `git commit -m "feat: article body extraction with graceful fallback"`

---

### Task 4: 요약 (Claude Haiku · 2~3줄 · 폴백 표시)

**Files:**
- Create: `src/summarize.py`
- Test: `tests/test_summarize.py`

**Interfaces:**
- Consumes: `Item` (Task 1)
- Produces: `summarize_item(item:Item, client, model:str) -> Item` — `item.body`가 있으면 그걸, 없으면 `item.raw_summary`를 입력으로 2~3줄 한국어 요약을 `item.summary`에 채워 반환. 본문이 없었거나 API 실패면 `item.summary_limited=True`.

- [ ] **Step 1: 실패 테스트 작성** — `tests/test_summarize.py` (가짜 client: `.messages.create`가 고정 텍스트 반환)
  - `test_summarizes_from_body`: `body`가 있으면 프롬프트에 body가 들어가고 `summary` 채워지며 `summary_limited=False`.
  - `test_falls_back_to_raw_summary_when_no_body`: `body=None`이면 `raw_summary` 사용, `summary_limited=True`.
  - `test_api_error_keeps_item`: client가 예외를 던지면 `summary`에 `raw_summary`가 들어가고 `summary_limited=True`, 예외 전파 안 함. *(Review Focus: Claude 오류)*
  - `test_prompt_requests_korean_2_3_lines`: 프롬프트에 한국어·2~3줄 지시 포함.
- [ ] **Step 2: 실패 확인** — Run: `pytest tests/test_summarize.py -v` · Expected: FAIL
- [ ] **Step 3: 구현** — Anthropic 메시지 호출(모델 = Global Constraints의 Haiku ID). 입력 선택·폴백·예외 처리는 테스트대로.
- [ ] **Step 4: 통과 확인** — Run: `pytest tests/test_summarize.py -v` · Expected: PASS
- [ ] **Step 5: 커밋** — `git commit -m "feat: Haiku summarization with body/raw fallback"`

---

### Task 5: 대시보드 렌더 (HTML · 반응형 · 소스 상태 푸터)

**Files:**
- Create: `src/render.py`, `templates/dashboard.html.j2`
- Test: `tests/test_render.py`

**Interfaces:**
- Consumes: `Digest`, `Section`, `Item`, `SourceStatus` (Task 1)
- Produces: `render_dashboard(digest:Digest) -> str` — 완성된 HTML 문자열.

- [ ] **Step 1: 실패 테스트 작성** — `tests/test_render.py`
  - `test_has_three_sections_with_titles`: 세 섹션 제목(마케팅·인플루언서/종합 뉴스/연예) 모두 포함.
  - `test_card_has_title_summary_source_link`: 항목의 헤드라인·요약·출처·원문 링크(`href`) 모두 렌더.
  - `test_limited_summary_marked`: `summary_limited=True` 항목에 "요약 근거 제한" 표시.
  - `test_empty_section_shows_message`: items가 빈 섹션은 "오늘 수집된 소식이 없습니다" 문구. *(Review Focus: 0건 섹션)*
  - `test_source_status_footer`: `ok=False` 소스가 푸터에 상태(예: "캐릿 · 응답 없음")로 노출. *(안티목표: 소스가 몰래 죽는 것)*
  - `test_shows_generated_at`: 상단에 생성 시각 표시.
- [ ] **Step 2: 실패 확인** — Run: `pytest tests/test_render.py -v` · Expected: FAIL
- [ ] **Step 3: 구현** — Jinja2 템플릿 + `render_dashboard`. 모바일 1열/데스크톱 구분 섹션의 반응형 CSS는 인라인. 카드·빈 섹션·상태 푸터·생성시각은 테스트대로.
- [ ] **Step 4: 통과 확인** — Run: `pytest tests/test_render.py -v` · Expected: PASS
- [ ] **Step 5: 커밋** — `git commit -m "feat: responsive dashboard HTML with source-status footer"`

---

### Task 6: 이메일 다이제스트 (헤드라인 · Gmail SMTP)

**Files:**
- Create: `src/email_digest.py`, `templates/email.html.j2`
- Test: `tests/test_email_digest.py`

**Interfaces:**
- Consumes: `Digest` (Task 1)
- Produces:
  - `build_email(digest:Digest, dashboard_url:str) -> tuple[str, str]` — `(subject, html_body)`. 본문은 섹션별 **헤드라인 리스트만**(요약 없음) + 대시보드 링크.
  - `send_email(subject:str, html:str, sender:str, app_password:str, recipient:str, smtp=smtplib.SMTP_SSL) -> None` — `smtp`는 주입 가능(테스트에서 가짜).

- [ ] **Step 1: 실패 테스트 작성** — `tests/test_email_digest.py`
  - `test_subject_has_date`: 제목에 날짜 포함(예 `오늘의 소식 — 12월 31일`).
  - `test_body_lists_headlines_grouped`: 본문에 섹션별 헤드라인 포함, 요약 문장은 미포함.
  - `test_body_has_dashboard_link`: `dashboard_url` 링크 포함.
  - `test_empty_section_noted`: 0건 섹션은 "오늘 소식 없음" 표기. *(Review Focus: 0건 섹션)*
  - `test_send_uses_smtp_login_and_sendmail`: 주입한 가짜 smtp에 `login(sender, app_password)`과 `sendmail`이 호출됨.
- [ ] **Step 2: 실패 확인** — Run: `pytest tests/test_email_digest.py -v` · Expected: FAIL
- [ ] **Step 3: 구현** — `build_email`(Jinja2, 헤드라인만), `send_email`(`email.mime`로 HTML 메일 구성, 주입된 `smtp`로 로그인·발송).
- [ ] **Step 4: 통과 확인** — Run: `pytest tests/test_email_digest.py -v` · Expected: PASS
- [ ] **Step 5: 커밋** — `git commit -m "feat: headline email digest via Gmail SMTP"`

---

### Task 7: 파이프라인 오케스트레이션 (수집→추출→요약→렌더→메일)

**Files:**
- Create: `src/pipeline.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: Task 2~6 전부.
- Produces: `run_pipeline(sources, config, now_kst, deps) -> Digest` — `deps`는 `fetch`/`claude_client`/`smtp`/`output_path`를 담은 객체(주입). `output_path`에 `index.html` 작성, 메일 발송. `main()`은 환경변수·설정에서 `deps`를 구성해 호출.

- [ ] **Step 1: 실패 테스트 작성** — `tests/test_pipeline.py` (피드 fixture·가짜 Claude·가짜 smtp·tmp 출력경로 주입)
  - `test_writes_index_html`: 실행 후 `output_path/index.html` 존재하고 세 섹션 포함.
  - `test_sends_email_once`: 가짜 smtp `sendmail` 1회 호출.
  - `test_section_with_all_sources_failed_renders_empty_message`: 한 섹션 전 소스 실패 시에도 완주하고 그 섹션에 "소식 없음" 렌더. *(Review Focus: 0건 섹션)*
  - `test_continues_when_one_item_summary_fails`: 한 항목 요약 예외여도 전체 완주, 그 항목 `summary_limited=True`. *(Review Focus: Claude 오류)*
- [ ] **Step 2: 실패 확인** — Run: `pytest tests/test_pipeline.py -v` · Expected: FAIL
- [ ] **Step 3: 구현** — 섹션별 `collect_section` → 각 Item `extract_body`→`summarize_item` → `Digest` 조립 → `render_dashboard`로 `index.html` 작성 → `build_email`/`send_email`. 단계별 예외는 해당 Item/소스에 국한되게 처리. `main()`에서 env(`ANTHROPIC_API_KEY`,`GMAIL_ADDRESS`,`GMAIL_APP_PASSWORD`) + 설정으로 실제 deps 구성.
- [ ] **Step 4: 통과 확인** — Run: `pytest tests/test_pipeline.py -v` · Expected: PASS
- [ ] **Step 5: 전체 회귀 + 커밋** — Run: `pytest -v` (전 테스트 PASS) · `git commit -m "feat: wire full pipeline collect->extract->summarize->render->email"`

---

### Task 8: 자동 실행 (GitHub Actions cron + Pages) · 세팅 문서

**Files:**
- Create: `.github/workflows/daily.yml`, `SETUP.md`
- Test: `tests/test_workflow.py`

**Interfaces:**
- Consumes: `src/pipeline.py:main` (Task 7)

- [ ] **Step 1: 실패 테스트 작성** — `tests/test_workflow.py`
  - `test_workflow_yaml_parses`: `daily.yml`이 유효한 YAML.
  - `test_cron_is_2200_utc`: `on.schedule.cron`에 `0 22 * * *`(=07:00 KST) 포함.
  - `test_workflow_references_secrets`: 잡 env/with에 `ANTHROPIC_API_KEY`,`GMAIL_ADDRESS`,`GMAIL_APP_PASSWORD` 참조.
  - `test_has_manual_dispatch`: `workflow_dispatch` 트리거 존재(수동 실행용).
- [ ] **Step 2: 실패 확인** — Run: `pytest tests/test_workflow.py -v` · Expected: FAIL
- [ ] **Step 3: 구현** — `daily.yml`: `schedule`(`0 22 * * *`) + `workflow_dispatch`, 체크아웃 → 파이썬 설치 → `pip install -r requirements.txt` → `python -m src.pipeline`(출력 `./public/index.html`) → GitHub Pages 배포 액션 → (메일은 파이프라인이 직접 발송). 시크릿은 `${{ secrets.* }}`로 주입. `SETUP.md`: GitHub 저장소 생성, Pages 활성화, Anthropic API 키 발급, Gmail 2단계 인증+앱 비밀번호 발급, 3개 시크릿 등록, 수동 `workflow_dispatch`로 첫 실행 확인 — 단계별.
- [ ] **Step 4: 통과 확인** — Run: `pytest tests/test_workflow.py -v && pytest -v` · Expected: PASS (전체)
- [ ] **Step 5: 커밋** — `git commit -m "feat: daily GitHub Actions workflow, Pages deploy, setup docs"`

---

## 참고: 세팅 단계 사용자 액션 (Task 8 완료 후 안내)

1. GitHub 저장소 생성(비공개 가능) + Pages 활성화.
2. Anthropic API 키 발급(console.anthropic.com) — 단계별 안내.
3. `goddnsska777@gmail.com` 2단계 인증 → 앱 비밀번호 발급.
4. 저장소 Secrets에 `ANTHROPIC_API_KEY`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD` 등록.
5. `workflow_dispatch`로 첫 실행 → 대시보드 URL·메일 확인.
