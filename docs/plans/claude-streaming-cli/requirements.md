# 요구사항 정의: claude-streaming-cli

## 기능 요구사항

### FR-1: 기본 스트리밍 호출
- Claude Code CLI를 subprocess로 실행하여 `--output-format stream-json`의 NDJSON 출력을 실시간으로 파싱한다.
- 텍스트 델타를 실시간으로 사용자에게 전달(yield/콜백)한다.

### FR-2: 프롬프트 및 옵션 전달
- 프롬프트 문자열을 CLI 인자 또는 stdin으로 전달한다.
- 모델(`--model`), 시스템 프롬프트(`--system-prompt`), 비용 한도(`--max-budget-usd`), 허용 도구(`--allowedTools`), 권한 모드(`--permission-mode`) 등 주요 CLI 옵션을 지원한다.

### FR-3: 다중 출력 형식
- text: 텍스트 델타만 실시간 출력 (기본값)
- events: 구조화된 이벤트를 줄 단위 JSON으로 출력
- json: 스트리밍 완료 후 전체 결과를 단일 JSON으로 출력

### FR-4: 도구 사용 이벤트 표시
- Claude Code의 도구 사용(Read, Edit, Bash, Grep 등) 이벤트를 파싱하여 표시한다.
- 도구 입력과 결과를 선택적으로 표시할 수 있다.

### FR-5: stdin 파이프 지원
- 파이프 입력(`cat file | stream-claude "분석해줘"`)을 프롬프트에 결합한다.

### FR-6: CLI 래퍼 도구
- `stream-claude` 명령으로 터미널에서 직접 실행할 수 있는 CLI를 제공한다.

### FR-7: 프로그래밍 API
- Python 패키지로 임포트하여 `StreamCLI` 클래스를 사용할 수 있다.
- 동기(`stream()`, `stream_text()`, `ask()`) 및 비동기(`astream()`) API를 제공한다.

### FR-8: 설정 파일 지원
- 프로젝트 레벨(`.stream-claude.json`)과 글로벌 레벨(`~/.config/stream-claude/config.json`) 설정 파일을 지원한다.
- 환경변수로 설정을 오버라이드할 수 있다.

## 비기능 요구사항

### NFR-1: 타임아웃 보호
- 프로세스 시작 타임아웃: 30초
- 첫 이벤트 대기 타임아웃: 60초
- 이벤트 간 유휴 타임아웃: 120초 (idle hang 방지)
- 전체 요청 타임아웃: 기본 300초, 사용자 설정 가능

### NFR-2: 에러 핸들링
- 프로세스 에러, API 에러, 파싱 에러를 3계층으로 분류하여 처리한다.
- 구조화된 에러 타입을 제공한다 (CLINotFound, Auth, Budget, Timeout).

### NFR-3: 비용 제어
- `--max-budget-usd`를 CLI에 전달한다.
- 래퍼 레벨에서 토큰 사용량을 추적하여 예상 비용을 계산한다.
- 세션 레벨 누적 비용 관리를 선택적으로 제공한다.

### NFR-4: 재시도
- API 에러(429, 500+) 시 최대 3회 재시도, 지수 백오프(2, 4, 8초).
- 프로세스 비정상 종료 시 최대 2회 재시도.

### NFR-5: 리소스 정리
- SIGINT, SIGTERM 시 subprocess를 gracefully 종료한다.
- 파이프를 닫고 프로세스를 kill하여 리소스 누수를 방지한다.

### NFR-6: 호환성
- Python 3.10 이상
- macOS, Linux 지원 (Windows WSL 부분 지원)
- Claude Code CLI v2.1.63 이상
