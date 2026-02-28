# 구현 태스크 목록: claude-streaming-cli

## Phase 1: 핵심 스트리밍 (1-2일)

### T1.1 프로젝트 초기화 [S]
- pyproject.toml 생성 (이름: stream-claude, Python 3.10+)
- 패키지 디렉토리 구조 생성 (stream_claude/, tests/, examples/)
- __init__.py에서 공개 API 정의
- 의존: 없음

### T1.2 StreamCLI 핵심 클래스 [S]
- client.py에 StreamCLI 클래스 구현
- _build_command(): prompt + 기본 옵션(model, output-format)으로 명령어 리스트 조립
- _spawn_process(): subprocess.Popen으로 프로세스 생성 (stdout=PIPE, stderr=PIPE)
- 의존: T1.1

### T1.3 NDJSON 파서 [S]
- parser.py에 NDJSONParser 구현
- parse_line(): 단일 줄 JSON 파싱, 실패 시 None 반환
- feed(): 바이트 청크를 줄 단위로 분리, 불완전 줄은 버퍼에 보관
- 의존: T1.1

### T1.4 텍스트 스트리밍 제너레이터 [S]
- client.py에 stream_text() 메서드 추가
- subprocess stdout -> NDJSONParser -> 텍스트 델타 추출 -> yield str
- 프로세스 종료 후 exit code 확인
- 의존: T1.2, T1.3

### T1.5 기본 에러 핸들링 [S]
- errors.py에 에러 클래스 정의 (StreamError, CLINotFoundError, ProcessError)
- client.py에서 FileNotFoundError(CLI 미설치), 비0 exit code 처리
- 의존: T1.1 (T1.3과 병렬 가능)

---

## Phase 2: 이벤트 시스템 + 옵션 지원 (2-3일)

### T2.1 이벤트 타입 정의 [S]
- events.py에 dataclass 기반 이벤트 타입 정의
- StreamEvent, TextEvent, ToolUseEvent, ToolResultEvent, ErrorEvent, DoneEvent, StreamResult
- 의존: 없음

### T2.2 EventRouter 구현 [M]
- router.py에 EventRouter 클래스 구현
- route(): raw JSON dict를 stream-json 메시지 스키마에 따라 적절한 StreamEvent로 변환
- stream-json의 실제 출력을 분석하여 매핑 로직 작성 필요
- 의존: T2.1

### T2.3 CLI 옵션 매핑 [S]
- client.py의 _build_command()에 추가 옵션 지원
- model, system_prompt, max_budget_usd, allowed_tools, permission_mode, effort, include_partial_messages, no_session_persistence
- 의존: T1.2

### T2.4 ConfigManager 구현 [M]
- config.py에 ConfigManager 클래스 구현
- 설정 우선순위: CLI 플래그 > 환경변수 > 프로젝트 설정 파일 > 글로벌 설정 > 기본값
- 환경변수 매핑 (STREAM_CLAUDE_MODEL, STREAM_CLAUDE_BUDGET 등)
- JSON/YAML 설정 파일 로딩
- 의존: 없음

### T2.5 OutputFormatter 구현 [S]
- formatter.py에 OutputFormatter 구현
- text 형식: TextEvent의 text만 출력
- events 형식: 이벤트를 줄 단위 JSON으로 출력
- json 형식: 모든 이벤트를 누적하여 최종 JSON 객체 출력
- 의존: T2.2

---

## Phase 3: 에러 핸들링 + 안정성 (2-3일)

### T3.1 ProcessWatchdog 구현 [M]
- watchdog.py에 ProcessWatchdog 클래스 구현
- idle 타이머: 이벤트 수신 시 리셋, 초과 시 프로세스 kill
- total 타이머: 전체 요청 시간 초과 시 프로세스 kill
- 스레드 기반 타이머 (동기 모드) / asyncio.timeout (비동기 모드)
- 의존: T1.2

### T3.2 재시도 로직 [M]
- retry.py에 RetryPolicy 클래스 구현
- 재시도 조건: 프로세스 비정상 종료 (max 2회), API 에러 이벤트 (max 3회)
- 지수 백오프 (2, 4, 8초)
- stream() 메서드에 재시도 래퍼 통합
- 의존: T1.4

### T3.3 비용 추적 모듈 [S]
- cost.py에 CostTracker 클래스 구현
- 모델별 가격 테이블 (input/output 토큰당 가격)
- 스트리밍 이벤트에서 토큰 정보 추출하여 누적
- 세션 레벨 비용 한도 초과 시 경고/차단
- 의존: T2.1

### T3.4 Graceful Shutdown [S]
- client.py에 signal 핸들러 등록 (SIGINT, SIGTERM)
- subprocess에 SIGTERM 전송 후 대기, 응답 없으면 SIGKILL
- 파이프 정리, 리소스 해제
- 의존: T3.1

### T3.5 에러 타입 세분화 [S]
- errors.py에 추가 에러 클래스: AuthenticationError, BudgetExceededError, TimeoutError, RetryExhaustedError
- stderr 메시지 파싱으로 에러 유형 자동 분류
- 의존: T1.5

---

## Phase 4: CLI 래퍼 + 비동기 지원 (2-3일)

### T4.1 CLI 엔트리포인트 [M]
- cli.py에 click 기반 CLI 구현
- 인자: prompt (positional), --model, --system, --budget, --tools, --format, --timeout, --cwd
- 엔트리포인트: pyproject.toml의 [project.scripts]에 stream-claude = "stream_claude.cli:main"
- 의존: Phase 1-3 전체

### T4.2 stdin 파이프 지원 [S]
- cli.py에서 sys.stdin이 tty가 아닌 경우 stdin 내용을 읽어 프롬프트에 결합
- "stdin 내용\n\n사용자 프롬프트" 형식으로 결합
- 의존: T4.1과 병렬

### T4.3 비동기 스트리밍 [M]
- client.py에 astream(), astream_text() 메서드 추가
- asyncio.create_subprocess_exec로 비동기 subprocess 생성
- async for line in process.stdout로 비동기 줄 읽기
- ProcessWatchdog의 asyncio 버전 통합
- 의존: T1.4, T3.1

### T4.4 출력 포맷팅 [S]
- rich 라이브러리로 텍스트 색상, 도구 사용 표시, 진행률 표시
- --no-color 옵션으로 일반 텍스트 출력 지원
- 의존: T4.1

### T4.5 설치 스크립트 [S]
- pyproject.toml에 빌드 설정, 의존성, 엔트리포인트 완성
- pip install -e . 로 개발 모드 설치 확인
- 의존: T4.1

---

## Phase 5: 테스트 + 문서화 (1-2일)

### T5.1 단위 테스트 [M]
- test_parser.py: NDJSONParser의 파싱, 버퍼링, 에러 케이스
- test_router.py: EventRouter의 이벤트 타입별 변환
- test_config.py: ConfigManager의 우선순위, 환경변수 매핑
- test_cost.py: CostTracker의 토큰 계산, 비용 추정
- 의존: 각 모듈 구현 완료 후

### T5.2 통합 테스트 [M]
- test_integration.py: mock subprocess로 전체 파이프라인 테스트
- 실제 Claude CLI 호출 테스트 (CI에서는 스킵, 로컬에서만)
- 에러 시나리오 (CLI 미설치, 인증 실패, 타임아웃) 테스트
- 의존: Phase 4 완료 후

### T5.3 예시 스크립트 [S]
- examples/basic_stream.py: 기본 텍스트 스트리밍
- examples/async_stream.py: 비동기 스트리밍
- examples/pipe_input.py: 파이프 입력 예시
- examples/cost_tracking.py: 비용 추적 예시
- 의존: Phase 4 완료 후

### T5.4 README 작성 [S]
- 설치, 빠른 시작, CLI 사용법, 프로그래밍 API, 설정, 에러 핸들링
- 의존: Phase 4 완료 후

---

## 태스크 요약

| Phase | 태스크 | S | M | L | 소계 |
|-------|--------|---|---|---|------|
| 1 | 핵심 스트리밍 | 5 | 0 | 0 | 5 |
| 2 | 이벤트 + 옵션 | 3 | 2 | 0 | 5 |
| 3 | 에러 + 안정성 | 3 | 2 | 0 | 5 |
| 4 | CLI + 비동기 | 3 | 2 | 0 | 5 |
| 5 | 테스트 + 문서 | 2 | 2 | 0 | 4 |
| **합계** | | **16** | **8** | **0** | **24** |

구현 순서: Phase 1 -> 2 -> 3 -> 4 -> 5 (순차, 각 Phase 내 태스크는 의존 관계에 따라 병렬 가능)
