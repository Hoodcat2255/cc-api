# cc-api

Claude Code CLI를 감싸는 Python 래퍼 라이브러리.
Claude Code CLI의 NDJSON 스트리밍 출력을 파싱하여 구조화된 Python 이벤트로 변환한다.

- CLI 도구, Python 라이브러리, HTTP API 서버 세 가지 방식으로 사용 가능
- Python 3.10+ | MIT 라이선스 | v0.1.0

## 아키텍처

```mermaid
graph TD
    subgraph 사용자 인터페이스
        A[CLI - cc-api]
        B[Python 라이브러리 - StreamCLI]
        C[HTTP API 서버 - FastAPI]
    end

    subgraph cc-api 내부
        D[StreamCLI]
        E[NDJSONParser]
        F[EventRouter]
    end

    subgraph 외부
        G[claude CLI 서브프로세스<br/>--output-format stream-json]
        H[Anthropic API]
    end

    A --> D
    B --> D
    C --> D
    D -->|서브프로세스 실행| G
    G -->|API 호출| H
    H -->|응답| G
    G -->|NDJSON stdout| E
    E -->|JSON 객체| F
    F -->|타입 이벤트<br/>TextEvent, ToolUseEvent 등| D
```

**데이터 흐름:**

```
Anthropic API → claude CLI (NDJSON stdout) → NDJSONParser → EventRouter → 타입 이벤트 → 사용자
```

## 프로젝트 구조

```
cc_api/
  __init__.py      - 패키지 public API (StreamCLI, 이벤트, 에러 export)
  client.py        - StreamCLI 클래스 (핵심 래퍼, stream/stream_text/ask/astream/astream_text)
  server.py        - FastAPI HTTP API 서버 (GET /health, POST /ask, POST /stream SSE)
  cli.py           - Click CLI (cc-api 명령어 진입점)
  events.py        - 이벤트 타입 (StreamEvent, TextEvent, ToolUseEvent, ToolResultEvent, ErrorEvent, DoneEvent, SystemEvent, StreamResult)
  config.py        - 설정 관리 (ConfigManager, 5단계 우선순위: CLI → env → project → global → defaults)
  parser.py        - NDJSONParser (바이트 스트림 → JSON 파싱)
  router.py        - EventRouter (raw JSON → 타입 이벤트 변환)
  cost.py          - CostTracker (비용 추적, 세션 예산, 모델별 가격)
  errors.py        - 에러 타입 계층 (StreamError 기반)
  retry.py         - RetryPolicy (지수 백오프, 프로세스/API 재시도)
  watchdog.py      - ProcessWatchdog (first_event/idle/total 타임아웃)
  formatter.py     - OutputFormatter (text/events/json 출력 포맷)
examples/          - 사용 예제 (basic_stream, async_stream, cost_tracking, pipe_input)
tests/             - 테스트 (14개 파일, 234개 테스트)
```

## 설치

### 선행 요구사항

Claude Code CLI가 설치되어 있어야 한다.

```bash
npm install -g @anthropic-ai/claude-code
```

### 패키지 설치

```bash
# 기본 설치 (CLI 도구 + 라이브러리)
pip install cc-api

# 개발 모드 설치
pip install -e ".[dev]"

# HTTP API 서버 포함 설치
pip install -e ".[server]"

# 전체 설치 (개발 + 서버)
pip install -e ".[dev,server]"
```

## 사용 방법

### 1. CLI

명령어: `cc-api`

```bash
# 기본 사용
cc-api "Python 제너레이터를 설명해줘"

# 파이프 입력
cat file.py | cc-api "이 코드를 리뷰해줘"

# 주요 옵션
cc-api --model opus "질문"
cc-api --system "간결하게 답변하라" "질문"
cc-api --budget 1.0 "질문"
cc-api --format json "질문"
cc-api --format events "질문"
cc-api --timeout 60 "질문"
cc-api --tools "Read,Grep" "질문"
cc-api --permission-mode dontAsk "질문"
cc-api --effort high "질문"
cc-api --no-retry "질문"

# 세션 이어가기
cc-api --continue "이어서 설명해줘"
cc-api --resume SESSION_ID "추가 질문"
cc-api --session-id my-session "질문"
```

**출력 포맷:**

| 포맷 | 설명 |
|------|------|
| `text` (기본) | 텍스트만 출력 |
| `events` | 이벤트별 JSON 라인 (NDJSON) |
| `json` | 최종 결과를 JSON으로 출력 |

### 2. Python 라이브러리

#### 동기 스트리밍

```python
from cc_api import StreamCLI

cli = StreamCLI(model="sonnet")

# 텍스트 청크 스트리밍
for chunk in cli.stream_text("파이썬이란?"):
    print(chunk, end="", flush=True)

# 구조화 이벤트 스트리밍
from cc_api import TextEvent, ToolUseEvent, DoneEvent

for event in cli.stream("코드를 작성해줘"):
    if isinstance(event, TextEvent):
        print(event.text, end="")
    elif isinstance(event, ToolUseEvent):
        print(f"[도구: {event.tool_name}]")
    elif isinstance(event, DoneEvent):
        print(f"\n비용: ${event.cost_usd:.4f}")

# 완전한 응답 받기
result = cli.ask("프랑스의 수도는?")
print(result.text)          # 응답 텍스트
print(result.tokens)        # {"input": N, "output": N, ...}
print(result.cost_usd)      # 비용 (USD)
print(result.session_id)    # 세션 ID
```

#### 비동기 스트리밍

```python
import asyncio
from cc_api import StreamCLI, TextEvent

async def main():
    cli = StreamCLI(model="sonnet")

    async for event in cli.astream("질문"):
        if isinstance(event, TextEvent):
            print(event.text, end="")

    # 텍스트만 비동기 스트리밍
    async for chunk in cli.astream_text("질문"):
        print(chunk, end="")

asyncio.run(main())
```

#### StreamCLI 생성자 파라미터

| 파라미터 | 타입 | 기본값 | 설명 |
|---------|------|--------|------|
| model | str \| None | None | 모델 이름 (sonnet, opus, haiku 등) |
| system_prompt | str \| None | None | 시스템 프롬프트 |
| max_budget_usd | float \| None | None | 최대 비용 (USD) |
| allowed_tools | list[str] \| None | None | 허용 도구 목록 |
| permission_mode | str \| None | None | 권한 모드 (default, acceptEdits, plan, dontAsk, bypassPermissions) |
| cwd | str \| None | None | 작업 디렉토리 |
| timeout_seconds | float | 300 | 전체 타임아웃 (초) |
| effort | str \| None | None | 노력 수준 (low, medium, high) |
| cli_path | str \| None | None | claude CLI 경로 (기본: 자동 탐지) |
| include_partial_messages | bool | False | 부분 메시지 포함 여부 |
| no_session_persistence | bool | True | 세션 저장 비활성화 (비대화형 기본값) |
| idle_timeout | float | 120 | 이벤트 간 최대 대기 시간 (초) |
| first_event_timeout | float | 60 | 첫 이벤트까지 최대 대기 시간 (초) |
| retry | bool | True | 자동 재시도 활성화 |
| max_retries | int | 3 | 최대 API 재시도 횟수 |
| session_budget_usd | float \| None | None | 세션 수준 예산 |
| session_id | str \| None | None | 특정 세션 ID |
| resume | str \| bool \| None | None | 세션 재개 (문자열=세션ID, True=최근 세션) |
| continue_conversation | bool | False | 가장 최근 대화 이어가기 |

### 3. HTTP API 서버

> **주의:** 이 서버는 인증(authentication)이 없습니다. 로컬 네트워크 또는 신뢰할 수 있는 내부 환경에서만 사용하세요. 공개 인터넷에 노출하지 마세요.

서버 시작:

```bash
cc-api-server
# 기본: 0.0.0.0:8000
```

## API 사양

### GET /health

응답:

```json
{"status": "ok", "version": "0.1.0"}
```

### POST /ask

요청 본문 (`PromptRequest`):

```json
{
  "prompt": "질문 텍스트",
  "model": "sonnet",
  "system_prompt": "시스템 프롬프트",
  "max_budget_usd": 1.0,
  "session_id": "abc123",
  "resume": "session-id-to-resume",
  "continue_conversation": false
}
```

필수 필드: `prompt` (나머지 optional)

응답 본문 (`AskResponse`):

```json
{
  "text": "응답 텍스트",
  "tokens": {"input": 100, "output": 50},
  "cost_usd": 0.0015,
  "tools_used": ["Read", "Grep"],
  "duration_seconds": 2.5,
  "num_turns": 1,
  "session_id": "abc123"
}
```

에러 응답:

| 상태 코드 | 원인 | 응답 형식 |
|-----------|------|----------|
| 503 | CLINotFoundError | `{"error": "...", "detail": "..."}` |
| 500 | StreamError | `{"error": "...", "detail": "..."}` |

### POST /stream

요청 본문: `PromptRequest`와 동일

SSE 이벤트 형식:

```
event: system
data: {"session_id": "abc123", "model": "sonnet"}

event: text
data: {"text": "응답 텍스트 청크"}

event: text
data: {"text": "추가 텍스트 청크"}

event: done
data: {"text": "전체 텍스트", "tokens": {...}, "cost_usd": 0.0015, "duration_seconds": 2.5, "num_turns": 1}

event: error
data: {"message": "에러 메시지", "code": null}
```

### curl 예시

```bash
# /ask 호출
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Hello"}'

# /stream SSE 호출
curl -N -X POST http://localhost:8000/stream \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Hello"}'
```

## 세션 관리

| 옵션 | 동작 |
|------|------|
| `no_session_persistence=True` (기본) | 세션이 저장되지 않음 |
| `no_session_persistence=False` | 세션 저장 활성화 |
| `resume=True` | 가장 최근 세션 재개 |
| `resume="session-id"` | 특정 세션 재개 |
| `continue_conversation=True` | 가장 최근 대화 이어가기 |
| `session_id="my-id"` | 특정 세션 ID 지정 |

`resume` 또는 `continue_conversation` 사용 시 세션 저장이 자동 활성화된다.
세션은 Claude Code CLI가 관리하며, cc-api는 CLI 옵션을 전달하는 역할이다.
HTTP API에서도 `session_id`, `resume`, `continue_conversation`을 지원한다.

## 이벤트 타입

모든 이벤트는 `StreamEvent` 기반 dataclass이다.

| 이벤트 | 필드 | 설명 |
|--------|------|------|
| SystemEvent | session_id, model | 세션 초기화 |
| TextEvent | text, snapshot | 텍스트 청크 (snapshot: 누적 텍스트) |
| ToolUseEvent | tool_name, tool_input, tool_use_id | 도구 호출 |
| ToolResultEvent | tool_name, output, tool_use_id, is_error | 도구 결과 |
| ErrorEvent | message, code | 에러 |
| DoneEvent | text, tokens, cost_usd, duration_seconds, num_turns, model_usage | 스트림 완료 |

`StreamResult` (`ask()`의 반환 타입):

| 필드 | 타입 | 설명 |
|------|------|------|
| text | str | 전체 응답 텍스트 |
| tokens | dict | 토큰 사용량 |
| cost_usd | float \| None | 비용 |
| tools_used | list[str] | 사용된 도구 목록 |
| duration_seconds | float | 소요 시간 |
| exit_code | int | 프로세스 종료 코드 |
| num_turns | int | 턴 수 |
| session_id | str | 세션 ID |

## 설정

5단계 우선순위 (높은 순서):

1. CLI 플래그 / 함수 인자
2. 환경변수 (`CC_API_` 접두사)
3. 프로젝트 설정 파일 (`.cc-api.json`, `.cc-api.yaml`, `.cc-api.yml` -- cwd부터 상위로 탐색)
4. 전역 설정 파일 (`~/.config/cc-api/config.json`)
5. 기본값

### 환경변수

| 변수 | 설명 |
|------|------|
| CC_API_MODEL | 기본 모델 |
| CC_API_BUDGET | 최대 비용 (USD) |
| CC_API_TIMEOUT | 타임아웃 (초) |
| CC_API_TOOLS | 허용 도구 (쉼표 구분) |
| CC_API_FORMAT | 출력 포맷 |
| CC_API_PERMISSION_MODE | 권한 모드 |
| CC_API_EFFORT | 노력 수준 |
| CC_API_CLI_PATH | claude CLI 경로 |

### 설정 파일 예시

`.cc-api.json`:

```json
{
  "model": "sonnet",
  "max_budget_usd": 5.0,
  "timeout_seconds": 600,
  "permission_mode": "dontAsk"
}
```

## 서비스 등록 (macOS launchd)

`~/Library/LaunchAgents/com.hoodcat.cc-api.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.hoodcat.cc-api</string>
    <key>ProgramArguments</key>
    <array>
        <string>/path/to/venv/bin/cc-api-server</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>/tmp/cc-api.stdout.log</string>
    <key>StandardErrorPath</key>
    <string>/tmp/cc-api.stderr.log</string>
</dict>
</plist>
```

서비스 관리:

```bash
launchctl load ~/Library/LaunchAgents/com.hoodcat.cc-api.plist
launchctl unload ~/Library/LaunchAgents/com.hoodcat.cc-api.plist
launchctl list | grep cc-api
```

## 개발

```bash
# 개발 모드 설치
pip install -e ".[dev,server]"

# 전체 테스트 실행
pytest

# 특정 테스트 파일 실행
pytest tests/test_parser.py -v

# 테스트 + 상세 출력
pytest -v --tb=short
```

테스트: 14개 파일, 234개 테스트 (pytest + pytest-asyncio)

## 에러 타입

에러 계층:

```
StreamError (기반)
├── CLINotFoundError      - claude CLI 미설치
├── ProcessError          - 서브프로세스 비정상 종료
│   └── AuthenticationError - 인증 실패
├── BudgetExceededError   - 예산 초과
├── TimeoutError          - 타임아웃 (first_event/idle/total)
├── RetryExhaustedError   - 재시도 소진
└── ParseError            - NDJSON 파싱 실패
```

## 라이선스

MIT
