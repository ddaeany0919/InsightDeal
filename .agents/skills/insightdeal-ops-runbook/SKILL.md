---
name: insightdeal-ops-runbook
description: >-
  InsightDeal(얼만데) 프로덕션 운영 인프라 SSH 접속, GCP/노트북 KR 워커/Cloudflare Pages 배포,
  뽐뿌 한국 IP DB 복구, 제휴 수익화(알리익스프레스 deep_link.htm, 쿠팡, 링크프라이스) 검증 시
  반드시 사용하는 운영 런북 스킬입니다.
---

# InsightDeal 프로덕션 운영 & 배포 런북

## 1. GCP 운영 서버 (FastAPI Backend · Port 8080)
- **프로젝트 / 존 / 인스턴스**: `insightdeal-54955` / `us-central1-c` / `instance-20261102-121125`
- **필수 SSH 사용자**: **`kth0000919@instance-20261102-121125`** (Windows 기본 계정 `kth00`으로 접속하면 `/home/kth0000919/InsightDeal` 쓰기 시 `Permission denied` 발생)
- **레포 / 환경변수 / Python venv / 서비스**:
  - 저장소 경로: `/home/kth0000919/InsightDeal`
  - 백엔드 `.env`: `/home/kth0000919/InsightDeal/backend/.env` (권한 `600`)
  - Python venv: `/home/kth0000919/InsightDeal/backend/venv/bin/python` (`lxml` 사용)
  - systemd 서비스: `insightdeal-backend.service`
  - 공개 API 도메인: `https://34.59.208.14.sslip.io`
- **Windows PowerShell SSH 실행 원칙**:
  - `gcloud.cmd compute ssh`에 다중 줄/따옴표/`$`가 섞인 `--command`를 직접 넘기면 PowerShell 파싱 오류가 발생하므로 **Python `subprocess.run` + UTF-8 base64 파이프**를 사용합니다:
    ```bash
    echo <BASE64_SCRIPT> | base64 -d | bash
    ```
- **표준 배포 절차**:
  1. `cd /home/kth0000919/InsightDeal && git pull --ff-only origin main`
  2. `sudo systemctl restart insightdeal-backend.service && systemctl is-active insightdeal-backend.service`

## 2. 유선 랜 노트북 KR-IP 워커 (`TH-LABTOP`)
- **SSH 대상**: **`kth00@192.168.219.103`** (OpenSSH 공개키 인증)
- **저장소 / venv / 스케줄러**:
  - 경로: `C:\Users\kth00\InsightDeal`
  - Python venv: `.venv-laptop\Scripts\python.exe` (`lxml` 설치됨)
  - Windows 예약 작업: `InsightDeal-KR-Worker` (`logs\laptop_kr_worker.log`)
- **원격 동기화 및 재시작 (비블로킹 원칙)**:
  - `ssh -o ConnectTimeout=5 -o BatchMode=yes kth00@192.168.219.103 "cd /d C:\Users\kth00\InsightDeal && git pull --ff-only origin main && git rev-parse --short HEAD"`
  - `git pull` 후 상시 실행 중인 `pythonw` 프로세스에 새 코드를 반영하려면 `Stop-ScheduledTask -TaskName 'InsightDeal-KR-Worker'` 후 `Start-ScheduledTask -TaskName 'InsightDeal-KR-Worker'`로 재기동이 필요합니다.
  - 노트북이 꺼져 있거나 절전 상태여도 배포를 중단하지 말고 상태만 보고합니다.

## 3. 뽐뿌 / 알리뽐뿌 한국 IP 크롤링 · GCP DB 치유 절차
- GCP VM(미국 IP)은 `ppomppu.co.kr`에서 HTTP 403 차단되므로 원글 재수집은 **로컬 한국 IP**에서 수행합니다.
- `AlippomppuScraper`는 반드시 `async with AlippomppuScraper(1) as sc:` 컨텍스트 내에서 실행합니다.
- 원격 DB 업데이트 시 `process_scraped_deal`은 기존 `ecommerce_link`가 비어 있거나 검색/커뮤니티 링크일 때만 덮어쓰므로, 오염된 기존 딜 복구 시에는 JSON 페이로드를 `$env:TEMP`에 생성 → `gcloud.cmd compute scp`로 `/tmp/*.json` 전송 → VM venv Python(`SessionLocal`, `Deal`, `apply_affiliate_monetization`)으로 `content_html`, `ecommerce_link`, `options_data`, `has_options`, `ai_summary_status='pending'` 직접 갱신 → **로컬/원격 임시 파일 즉시 삭제** → `insightdeal-backend.service` 재시작 순으로 진행합니다.

## 4. 웹 프론트엔드 (Cloudflare Pages)
- 공개 URL: `https://eolmande.pages.dev`
- 빌드/배포는 반드시 `frontend-web/` 디렉터리에서 수행하며 루트에 `.wrangler` 디렉터리를 남기지 않습니다:
  1. `cd frontend-web && npm run build:web-static`
  2. `npx wrangler pages deploy out --project-name eolmande`

## 5. 제휴 수익화 불변 규격
- **알리익스프레스 Portals**:
  - Portal Tracking ID 이름(`default`)이 아니라 링크 변환기에서 발급된 **계정 전용 단축키(`AFFILIATE_ALIEXPRESS_ID=_c4t7H1zb`)**를 사용합니다. (`default`는 `deep_link.htm`에서 `best.aliexpress.com`으로 리젝됨)
  - 링크 생성은 반드시 `https://s.click.aliexpress.com/deep_link.htm?aff_short_key=<ID>&dl_target_url=<ENCODED_URL>` 게이트웨이를 사용해야 `aff_fcid`·`tt=CPS_NORMAL` 서명이 정상 발급됩니다.
- **쿠팡 파트너스**: `AFFILIATE_COUPANG_LPTAG=AF4452088` (`AFFSDP`/`AFFSRP`)
- **링크프라이스**: `AFFILIATE_LINKPRICE_ID=A100703609` (`newtip.net/click.php`)
- **상태 확인 API**: `GET https://34.59.208.14.sslip.io/api/coupang/stats`
