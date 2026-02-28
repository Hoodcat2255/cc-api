# 아키텍처 설계: claude-streaming-cli

## 패턴

CLI 래퍼 패턴 + 이벤트 스트림 파이프라인

사용자 프로세스에서 Claude Code CLI를 subprocess로 실행하고, stdout의 NDJSON 스트림을 파이프라인으로 파싱/변환하여 구조화된 이벤트를 제공한다.

## 기술 스택

- 언어: Python 3.10+
- 패키지 관리: pyproject.toml (PEP 621)
- CLI 프레임워크: click (또는 argparse)
- 비동기: asyncio (subprocess)
- 포맷팅: rich (선택)
- 테스트: pytest + pytest-asyncio
- 의존성: 표준 라이브러리 위주 (subprocess, json, asyncio, dataclasses)

## 프로젝트 구조

```
stream-claude/
├── pyproject.toml
├── stream_claude/
│   ├── __init__.py          # 패키지 공개 API
│   ├── client.py            # StreamCLI 핵심 클래스
│   ├── parser.py            # NDJSONParser (줄 단위 파싱, 버퍼링)
│   ├── events.py            # 이벤트 타입 정의 (dataclass)
│   ├── router.py            # EventRouter (raw JSON -> 구조화 이벤트)
│   ├── formatter.py         # OutputFormatter (text, events, json)
│   ├── config.py            # ConfigManager (환경변수, 설정 파일)
│   ├── errors.py            # 에러 타입 정의
│   ├── watchdog.py          # ProcessWatchdog (타임아웃 관리)
│   ├── cost.py              # 비용 추적 모듈
│   ├── retry.py             # 재시도 로직
│   └── cli.py               # CLI 엔트리포인트 (click)
├── tests/
│   ├── test_parser.py
│   ├── test_router.py
│   ├── test_client.py
│   ├── test_config.py
│   └── test_integration.py
└── examples/
    ├── basic_stream.py
    ├── async_stream.py
    ├── pipe_input.py
    └── cost_tracking.py
```

## 컴포넌트 설계

### StreamCLI (client.py)

핵심 클래스. CLI 명령어 조립, subprocess 관리, 스트리밍 제너레이터 제공.

공개 메서드:
- `stream(prompt, **kwargs) -> Generator[StreamEvent]` - 구조화 이벤트 스트리밍
- `stream_text(prompt, **kwargs) -> Generator[str]` - 텍스트만 스트리밍
- `ask(prompt, **kwargs) -> StreamResult` - 전체 응답 대기
- `ask_json(prompt, **kwargs) -> dict` - JSON 응답
- `astream(prompt, **kwargs) -> AsyncGenerator[StreamEvent]` - 비동기 스트리밍

내부 메서드:
- `_build_command(prompt, options) -> list[str]` - CLI 명령어 조립
- `_spawn_process(cmd) -> subprocess.Popen` - subprocess 생성
- `_read_stream(process) -> Generator[dict]` - raw NDJSON 읽기

### NDJSONParser (parser.py)

줄 단위 NDJSON 파싱. 불완전 줄 버퍼링 처리.

- `parse_line(line: str) -> dict | None` - 단일 줄 파싱
- `feed(chunk: bytes) -> list[dict]` - 바이트 청크 -> 파싱된 객체 목록

### EventRouter (router.py)

raw JSON 객체를 구조화된 StreamEvent로 변환.

- `route(raw: dict) -> StreamEvent` - JSON -> 이벤트 변환
- 이벤트 타입 매핑: system, assistant, tool_use, tool_result, error, done

### 이벤트 타입 (events.py)

```python
@dataclass
class StreamEvent:
    type: str
    timestamp: float

@dataclass
class TextEvent(StreamEvent):
    text: str
    snapshot: str  # 누적 텍스트

@dataclass
class ToolUseEvent(StreamEvent):
    tool_name: str
    tool_input: dict

@dataclass
class ToolResultEvent(StreamEvent):
    tool_name: str
    output: str

@dataclass
class ErrorEvent(StreamEvent):
    message: str
    code: str | None

@dataclass
class DoneEvent(StreamEvent):
    text: str
    tokens: dict  # {"input": N, "output": N}
    cost_usd: float | None
    duration_seconds: float

@dataclass
class StreamResult:
    text: str
    tokens: dict
    cost_usd: float | None
    tools_used: list[str]
    duration_seconds: float
    exit_code: int
```

## 데이터 흐름

```
[사용자 호출]
     |
     v
[StreamCLI._build_command()]  -- 옵션 검증 + 명령어 조립
     |
     v
[subprocess.Popen]  -- claude -p <prompt> --output-format stream-json ...
     |
     v
[stdout 바이트 스트림]
     |
     v
[NDJSONParser.feed()]  -- 줄 단위 파싱 + 버퍼링
     |
     v
[EventRouter.route()]  -- raw dict -> StreamEvent 변환
     |
     v
[ProcessWatchdog.feed()]  -- 타임아웃 체크 (병렬)
     |
     v
[CostTracker.track()]  -- 토큰/비용 누적 (병렬)
     |
     v
[yield StreamEvent]  -- 호출자에게 전달
     |
     v
[OutputFormatter]  -- (CLI 모드에서만) 화면 출력
```

## 의존 관계

```
cli.py -> client.py -> parser.py
                    -> router.py -> events.py
                    -> watchdog.py
                    -> retry.py
                    -> errors.py
       -> config.py
       -> formatter.py -> events.py
       -> cost.py
```

순환 의존 없음. events.py와 errors.py는 리프 모듈.
