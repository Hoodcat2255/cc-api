# Claude Code CLI를 이용한 Anthropic API 스트리밍 구현 설계 문서

> 작성일: 2026-02-28
> 상태: 초안
> 기반 리서치: research-claude-code-cli-programmatic-usage-20260228.md, research-anthropic-api-streaming-20260228.md

---

## 1. 구현 가능성 평가: 세 가지 접근법 비교

### 접근법 A: Claude Code CLI subprocess 호출 (stream-json)

사용자의 프로세스에서 `claude -p --output-format stream-json` 명령을 subprocess로 실행하고, stdout에서 NDJSON을 한 줄씩 읽어 실시간 처리한다.

장점:
- 설치가 간단하다. `claude` CLI만 설치되어 있으면 동작한다.
- Claude Code의 모든 기능(도구 사용, MCP 서버, 권한 제어, 워크스페이스 인식 등)을 그대로 활용한다.
- 별도 API 키 없이 `claude auth login`으로 인증된 세션을 사용할 수 있다.
- `--allowedTools`, `--permission-mode`, `--max-budget-usd` 등 자동화 제어 옵션이 풍부하다.
- `--system-prompt`, `--model`, `--effort` 등 프롬프트 옵션을 CLI 플래그로 직접 전달한다.
- `--include-partial-messages`로 부분 메시지 청크까지 수신 가능하다.

단점:
- subprocess 관리 오버헤드가 존재한다 (프로세스 생성, stdin/stdout 파이프, 종료 처리).
- `stream-json`의 메시지 스키마가 공식 문서에 완전히 기술되지 않았다 (GitHub Issue #24594).
- Claude Code 프로세스의 콜드스타트 시간이 있다 (Node.js 런타임 로딩).
- 에러 발생 시 stderr 파싱이 필요하며, 구조화된 에러 객체가 아닌 텍스트 메시지다.
- Claude Code 바이너리 버전에 의존하므로, CLI 업데이트 시 출력 형식이 변경될 수 있다.
- subprocess의 비정상 종료(crash, OOM)를 별도로 모니터링해야 한다.

적합한 사용 사례:
- 로컬 개발 환경에서 빠르게 스트리밍을 구현하고 싶을 때
- Claude Code의 도구 사용(Read, Edit, Bash 등) 기능이 필요한 에이전틱 워크플로우
- Claude.ai 구독 기반 인증을 사용하는 개인 도구
- 프로토타이핑 및 내부 자동화 스크립트

기술적 제약:
- Claude Code CLI가 시스템에 설치되어 있어야 한다 (npm 또는 standalone)
- Node.js 런타임이 필요하다 (CLI 의존)
- macOS, Linux, Windows(WSL) 지원. 순수 Windows는 제한적이다.
- 동시 요청 시 각각 별도 프로세스가 생성되어 리소스 소비가 크다.

### 접근법 B: Anthropic SDK 직접 사용 (Messages API streaming)

Python SDK (`anthropic`) 또는 TypeScript SDK (`@anthropic-ai/sdk`)를 사용하여 Messages API에 직접 `stream: true` 요청을 보낸다.

장점:
- API와 직접 통신하므로 가장 낮은 지연 시간(latency)을 달성한다.
- 구조화된 에러 타입(`RateLimitError`, `APIConnectionError` 등)으로 정밀한 에러 핸들링이 가능하다.
- 자동 재시도(429, 500+, 연결 에러)가 SDK에 내장되어 있다.
- `.stream()` 고수준 API로 메시지 누적, `text_stream`, `get_final_message()` 등 편의 기능을 제공한다.
- Extended thinking, tool use, web search, citations 등 모든 API 기능의 스트리밍을 지원한다.
- 토큰 사용량 추적이 정밀하다 (`message_start`, `message_delta` 이벤트).
- 서버 사이드 앱, 마이크로서비스, 서버리스 함수에서 사용할 수 있다.

단점:
- API 키(`ANTHROPIC_API_KEY`)가 필수이다. Claude.ai 구독 인증은 사용할 수 없다.
- Claude Code의 도구(Read, Edit, Bash, Grep 등)를 사용할 수 없다. 도구 호출은 직접 구현해야 한다.
- MCP 서버 연동, 워크스페이스 인식 등 Claude Code 고유 기능이 없다.
- 시스템 프롬프트, 컨텍스트 관리, 멀티턴 대화를 직접 구현해야 한다.
- 알려진 이슈: idle hang, 대용량 tool_use 조기 종료, 첫 토큰 지연 등.

적합한 사용 사례:
- 프로덕션 서비스에서 안정적인 스트리밍이 필요할 때
- API 수준의 정밀 제어(토큰, 비용, 재시도)가 필요할 때
- Claude Code의 에이전틱 기능이 불필요하고, 순수 텍스트 생성이 목적일 때
- 서버 사이드 앱, 챗봇, 실시간 번역 등 서비스 개발

기술적 제약:
- Anthropic API 키 필요 (유료)
- Rate limit (RPM, TPM, TPD) 관리 필요
- Tool use 구현 시 도구 실행 로직을 직접 작성해야 한다
- 컨텍스트 윈도우(200K) 내에서 메시지 관리를 직접 해야 한다

### 접근법 C: Claude Code Agent SDK 사용

`@anthropic-ai/claude-code` (TypeScript) 또는 `claude-agent-sdk` (Python)을 사용하여 Claude Code를 프로그래밍 방식으로 통합한다.

장점:
- Claude Code CLI의 모든 기능을 구조화된 API로 사용한다.
- subprocess 관리를 SDK가 처리하므로 안정적이다.
- 스트리밍 모드와 단일 응답 모드를 모두 지원한다.
- `PermissionMode`, `allowedTools` 등의 타입 정의가 제공된다.
- 모델 기능 확인(`supportsEffort`, `supportedEffortLevels` 등) 메서드가 있다.
- 프로덕션 통합을 위한 공식 권장 접근법이다.

단점:
- SDK가 내부적으로 Claude Code CLI를 subprocess로 실행하므로, CLI 설치가 여전히 필요하다.
- Agent SDK 자체의 문서가 아직 발전 중이다.
- 추가 의존성 (npm 패키지 또는 pip 패키지).
- CLI 래퍼이므로, API 직접 호출 대비 오버헤드가 있다.
- Python SDK (`claude-agent-sdk`)는 TypeScript 대비 기능이 제한적일 수 있다.

적합한 사용 사례:
- Claude Code의 에이전틱 기능 + 안정적인 프로그래밍 인터페이스가 동시에 필요할 때
- 프로덕션 환경에서 Claude Code를 통합하는 서비스 개발
- Claude Code의 도구 사용과 스트리밍을 모두 활용하는 복잡한 워크플로우
- TypeScript/Node.js 기반 서비스에서 Claude Code를 모듈로 임포트할 때

기술적 제약:
- Claude Code CLI가 시스템에 설치되어 있어야 한다
- Node.js 런타임 필요 (CLI 의존)
- API 문서가 CLI에 비해 아직 성숙하지 않은 부분이 있다

### 비교 요약표

| 기준 | A: CLI subprocess | B: SDK 직접 | C: Agent SDK |
|------|-------------------|-------------|--------------|
| 설치 난이도 | 낮음 (CLI만) | 낮음 (pip/npm) | 중간 (CLI + SDK) |
| 스트리밍 안정성 | 중간 | 높음 | 중-높음 |
| 도구 사용 (Read, Edit 등) | 지원 | 미지원 | 지원 |
| API 키 필요 | 선택 | 필수 | 선택 |
| 에러 핸들링 | 텍스트 파싱 | 구조화된 타입 | 구조화된 타입 |
| 지연 시간 | 중간 (프로세스 오버헤드) | 낮음 | 중간 |
| 비용 제어 | --max-budget-usd | 수동 토큰 추적 | --max-budget-usd |
| 문서 성숙도 | 높음 | 높음 | 중간 |
| 프로덕션 적합도 | 중간 | 높음 | 높음 |
| 학습 곡선 | 낮음 | 중간 | 중간 |

---

## 2. 권장 접근법

사용자의 요구사항 "Claude Code에 프롬프트 옵션을 주고 커맨드로 응답을 받되, 스트림으로 받고 싶다"를 분석하면:

- "Claude Code에" -> Claude Code CLI를 사용하고자 한다
- "프롬프트 옵션을 주고" -> CLI 플래그로 옵션을 전달한다
- "커맨드로 응답을 받되" -> 커맨드라인에서 실행한다
- "스트림으로 받고 싶다" -> 실시간 스트리밍 출력이 필요하다

이 요구사항에 가장 직접적으로 부합하는 것은 접근법 A (CLI subprocess + stream-json)이다.

권장: 접근법 A를 1순위로, 접근법 C를 2순위로 제안한다.

이유:
1. 사용자가 명시적으로 "Claude Code"와 "커맨드"를 언급했으므로, CLI 기반 접근이 가장 자연스럽다.
2. 추가 SDK 설치 없이 기존 `claude` CLI만으로 즉시 사용 가능하다.
3. `--output-format stream-json`이 정확히 사용자의 요구를 충족한다.
4. 도구 사용, MCP 서버, 권한 제어 등 Claude Code 고유 기능을 그대로 활용할 수 있다.
5. 프로토타이핑 후 프로덕션으로 발전시킬 때 접근법 C (Agent SDK)로 자연스럽게 전환 가능하다.

만약 사용자가 서버 사이드 서비스를 개발하거나, Claude Code의 에이전틱 기능이 불필요하고 순수 텍스트 스트리밍만 원한다면 접근법 B (Anthropic SDK)를 권장한다.

---

## 3. 아키텍처 설계 (접근법 A 기준)

### 3.1 시스템 구성도

```
[사용자 / 호출 스크립트]
        |
        | (프롬프트 + 옵션)
        v
+-------------------+
| StreamCLI Wrapper |  (Python 또는 Node.js)
|                   |
| - 옵션 파싱       |
| - 명령어 조립     |
| - subprocess 관리 |
| - NDJSON 파서     |
| - 에러 핸들러     |
| - 출력 포맷터     |
+-------------------+
        |
        | subprocess.Popen / child_process.spawn
        v
+-------------------+
| claude CLI        |  (Claude Code v2.1.63+)
| -p <prompt>       |
| --output-format   |
|   stream-json     |
| --model <model>   |
| (기타 옵션)       |
+-------------------+
        |
        | Anthropic API (HTTPS)
        v
+-------------------+
| Anthropic API     |
| Messages endpoint |
| (SSE streaming)   |
+-------------------+
```

### 3.2 데이터 흐름

1단계 - 입력 처리:
```
사용자 입력 (프롬프트 문자열 + 옵션)
    -> StreamCLI.run(prompt, options)
    -> CLI 명령어 조립: ["claude", "-p", prompt, "--output-format", "stream-json", ...]
    -> subprocess 생성 (stdin 닫기, stdout 파이프)
```

2단계 - 스트리밍 처리:
```
claude CLI stdout (NDJSON)
    -> 줄 단위 읽기 (readline)
    -> JSON 파싱 (각 줄이 독립 JSON 객체)
    -> 이벤트 분류:
       - system 메시지: 초기화 정보 (무시 또는 로깅)
       - assistant 메시지: 텍스트 청크 (사용자에게 출력)
       - tool_use 메시지: 도구 사용 정보 (로깅 또는 표시)
       - result 메시지: 최종 결과
       - error 메시지: 에러 처리
    -> 콜백 또는 yield로 호출자에게 전달
```

3단계 - 종료 처리:
```
프로세스 종료
    -> exit code 확인 (0: 성공, 비0: 에러)
    -> stderr 수집 (에러 메시지)
    -> 리소스 정리 (파이프 닫기)
    -> 결과/에러 반환
```

### 3.3 주요 컴포넌트

| 컴포넌트 | 역할 | 설명 |
|----------|------|------|
| `StreamCLI` | 핵심 래퍼 클래스 | CLI 명령어 조립, subprocess 관리, 옵션 검증 |
| `NDJSONParser` | 스트림 파서 | stdout에서 줄 단위로 JSON 파싱, 불완전 줄 버퍼링 |
| `EventRouter` | 이벤트 분배기 | 파싱된 이벤트를 타입별로 분류하여 핸들러에 전달 |
| `OutputFormatter` | 출력 포맷터 | 스트리밍 텍스트를 사용자가 원하는 형식으로 변환 |
| `ErrorHandler` | 에러 처리기 | 프로세스 에러, 파싱 에러, 타임아웃 처리 |
| `ConfigManager` | 설정 관리 | CLI 옵션, 환경변수, 설정 파일 통합 관리 |

---

## 4. 인터페이스 설계

### 4.1 CLI 인터페이스

사용자가 직접 터미널에서 호출하는 래퍼 CLI의 인터페이스:

```bash
# 기본 스트리밍 호출
stream-claude "이 프로젝트를 분석해줘"

# 모델 지정
stream-claude --model opus "복잡한 문제를 풀어줘"

# 시스템 프롬프트
stream-claude --system "당신은 보안 전문가입니다" "이 코드의 취약점을 찾아줘"

# 비용 제한
stream-claude --budget 1.0 "긴 분석을 수행해줘"

# 출력 형식 제어
stream-claude --format text "설명해줘"           # 텍스트만 (기본값)
stream-claude --format json "JSON으로 응답해줘"   # 최종 JSON
stream-claude --format events "분석해줘"          # 전체 이벤트 스트림

# 도구 제한
stream-claude --tools "Read,Grep" "코드를 분석해줘"

# stdin 파이프
cat error.log | stream-claude "이 에러를 분석해줘"
git diff | stream-claude "변경사항을 리뷰해줘"

# 작업 디렉토리 지정
stream-claude --cwd /path/to/project "프로젝트를 설명해줘"

# 조합 사용
git diff | stream-claude \
  --model sonnet \
  --system "시니어 개발자처럼 리뷰해줘" \
  --budget 2.0 \
  --tools "Read,Grep,Glob" \
  "이 PR을 리뷰해줘"
```

### 4.2 프로그래밍 API (Python)

```python
from stream_claude import StreamCLI

# 인스턴스 생성
cli = StreamCLI(
    model="sonnet",
    system_prompt="한국어로 답변하세요.",
    max_budget_usd=1.0,
    allowed_tools=["Read", "Grep", "Glob"],
    cwd="/path/to/project",
    timeout_seconds=300,
)

# 1. 동기 스트리밍 (제너레이터)
for event in cli.stream("이 프로젝트를 분석해줘"):
    if event.type == "text":
        print(event.text, end="", flush=True)
    elif event.type == "tool_use":
        print(f"\n[도구 사용: {event.tool_name}]")
    elif event.type == "error":
        print(f"\n[에러: {event.message}]")

# 2. 텍스트만 스트리밍
for chunk in cli.stream_text("설명해줘"):
    print(chunk, end="", flush=True)

# 3. 전체 응답 대기
result = cli.ask("간단한 질문")
print(result.text)
print(f"토큰: {result.tokens_used}")

# 4. JSON 응답
data = cli.ask_json("파일 목록을 JSON으로 줘")
print(data)

# 5. 비동기 스트리밍
import asyncio

async def main():
    async for event in cli.astream("비동기로 분석해줘"):
        if event.type == "text":
            print(event.text, end="", flush=True)

asyncio.run(main())
```

### 4.3 스트리밍 출력 형식

stream-json 모드에서 Claude Code CLI가 출력하는 NDJSON 이벤트를 파싱하여 사용자에게 다음 세 가지 형식으로 제공한다.

형식 1 - text (기본): 텍스트 델타만 실시간 출력
```
분석 결과를 말씀드리겠습니다...

이 프로젝트는 Python으로 작성된 웹 서비스로...
```

형식 2 - events: 구조화된 이벤트를 줄 단위 JSON으로 출력
```json
{"type":"start","model":"claude-sonnet-4-5-20250929","timestamp":"2026-02-28T12:00:00Z"}
{"type":"text","content":"분석 결과를"}
{"type":"text","content":" 말씀드리겠습니다."}
{"type":"tool_use","tool":"Read","input":{"file_path":"src/main.py"}}
{"type":"tool_result","tool":"Read","output":"...file contents..."}
{"type":"text","content":"이 파일은..."}
{"type":"done","tokens":{"input":150,"output":420},"cost_usd":0.0023}
```

형식 3 - json: 스트리밍 완료 후 전체 결과를 하나의 JSON으로 출력
```json
{
  "text": "분석 결과를 말씀드리겠습니다...",
  "model": "claude-sonnet-4-5-20250929",
  "tokens": {"input": 150, "output": 420},
  "cost_usd": 0.0023,
  "tools_used": ["Read"],
  "duration_seconds": 12.5
}
```

### 4.4 설정/옵션 체계

설정 우선순위 (높은 것이 낮은 것을 오버라이드):

1. CLI 플래그 (최우선)
2. 환경변수
3. 프로젝트 설정 파일 (`.stream-claude.json` 또는 `.stream-claude.yaml`)
4. 글로벌 설정 파일 (`~/.config/stream-claude/config.json`)
5. 기본값

환경변수 매핑:
```
STREAM_CLAUDE_MODEL       -> --model
STREAM_CLAUDE_BUDGET      -> --budget
STREAM_CLAUDE_TIMEOUT     -> --timeout
STREAM_CLAUDE_TOOLS       -> --tools
STREAM_CLAUDE_FORMAT      -> --format
ANTHROPIC_API_KEY         -> (Claude Code에 전달)
```

프로젝트 설정 파일 예시 (`.stream-claude.json`):
```json
{
  "model": "sonnet",
  "system_prompt": "한국어로 답변하세요.",
  "max_budget_usd": 2.0,
  "timeout_seconds": 300,
  "allowed_tools": ["Read", "Grep", "Glob"],
  "permission_mode": "dontAsk",
  "include_partial_messages": false
}
```

---

## 5. 핵심 구현 스펙

### 5.1 스트리밍 처리 파이프라인

```
subprocess.stdout (바이트 스트림)
    |
    v
[LineBuffer] --- 불완전 줄 버퍼링 ---
    |                                |
    v                                v
[완전한 줄] <-------- [다음 청크와 병합]
    |
    v
[JSON 파서] --- json.loads(line) ---
    |                              |
    v                              v
[유효한 이벤트]              [파싱 실패: 로깅 후 스킵]
    |
    v
[이벤트 라우터]
    |
    +--> type == "system"    -> 초기화 정보 저장
    +--> type == "assistant" -> 텍스트 추출 -> 콜백/yield
    +--> type == "tool_use"  -> 도구 정보 추출 -> 콜백/yield
    +--> type == "result"    -> 최종 결과 저장
    +--> type == "error"     -> 에러 핸들러로 전달
    |
    v
[OutputFormatter] -> 사용자 지정 형식으로 출력
```

NDJSON 파싱 시 주의사항:
- `subprocess.PIPE`에서 `readline()`을 사용하면 줄 단위로 읽을 수 있다.
- 매우 긴 줄(예: 대용량 tool_result)이 올 수 있으므로, 줄 크기 제한을 두지 않는다.
- `\n`으로 분리되지 않는 불완전 청크가 올 수 있으므로, 버퍼링 로직이 필요하다.

### 5.2 에러 핸들링 전략

에러를 세 계층으로 분류한다.

계층 1 - 프로세스 에러 (복구 불가):
- Claude Code CLI가 설치되지 않음: `FileNotFoundError` -> 설치 안내 메시지
- 인증 실패: exit code 비0 + stderr에 "auth" 관련 메시지 -> 인증 안내
- 프로세스 crash (SIGKILL, OOM): 비정상 종료 -> 리소스 정리 + 에러 보고

계층 2 - API 에러 (조건부 복구):
- Rate limit (stream-json 이벤트에 error 타입으로 전달): 대기 후 재시도
- 모델 과부하: `--fallback-model` 옵션이 있으면 대체 모델로 재시도
- 네트워크 에러: 지수 백오프로 재시도

계층 3 - 파싱 에러 (스킵 가능):
- NDJSON 파싱 실패 (불완전 JSON): 해당 줄 스킵, 경고 로깅
- 예상치 못한 이벤트 타입: 무시하고 계속 진행

에러 핸들링 코드 패턴 (Python):
```python
class StreamError(Exception):
    """스트리밍 에러 기본 클래스"""
    pass

class CLINotFoundError(StreamError):
    """Claude CLI가 설치되지 않음"""
    pass

class AuthenticationError(StreamError):
    """인증 실패"""
    pass

class BudgetExceededError(StreamError):
    """비용 한도 초과"""
    pass

class TimeoutError(StreamError):
    """타임아웃"""
    pass
```

### 5.3 타임아웃/재시도 정책

타임아웃:
- 프로세스 시작 타임아웃: 30초 (CLI 콜드스타트 허용)
- 첫 이벤트 대기 타임아웃: 60초 (모델 로딩 + 첫 토큰 생성)
- 이벤트 간 유휴 타임아웃: 120초 (idle hang 방지)
- 전체 요청 타임아웃: 기본 300초 (5분), 사용자 설정 가능

재시도:
- 프로세스 에러: 재시도하지 않음 (CLI 설치/인증 문제는 재시도로 해결 불가)
- API 에러 (stream-json에서 error 이벤트): 최대 3회 재시도, 지수 백오프 (2초, 4초, 8초)
- 네트워크 에러 (프로세스 비정상 종료): 최대 2회 재시도

타임아웃 구현 (Python):
```python
import signal
import threading

class ProcessWatchdog:
    """프로세스 타임아웃 감시자"""

    def __init__(self, process, idle_timeout=120, total_timeout=300):
        self.process = process
        self.idle_timeout = idle_timeout
        self.total_timeout = total_timeout
        self._last_event_time = time.time()
        self._start_time = time.time()
        self._timer = None

    def feed(self):
        """이벤트 수신 시 호출하여 idle 타이머 리셋"""
        self._last_event_time = time.time()

    def check(self):
        """타임아웃 체크"""
        now = time.time()
        if now - self._start_time > self.total_timeout:
            self.process.kill()
            raise TimeoutError("전체 타임아웃 초과")
        if now - self._last_event_time > self.idle_timeout:
            self.process.kill()
            raise TimeoutError("유휴 타임아웃 초과 (idle hang 감지)")
```

### 5.4 비용 제어 메커니즘

3단계 비용 제어:

1단계 - CLI 레벨 (--max-budget-usd):
   Claude Code의 내장 비용 제한을 활용한다. 한도 초과 시 CLI가 자체적으로 중단한다.
   ```bash
   claude -p "..." --max-budget-usd 1.0 --output-format stream-json
   ```

2단계 - 래퍼 레벨 (예상 비용 추적):
   스트리밍 이벤트에서 토큰 사용량을 추적하여 누적 비용을 계산한다.
   ```python
   # 모델별 가격 (2026-02 기준, $/1M tokens)
   PRICING = {
       "claude-opus-4-6":            {"input": 15.0,  "output": 75.0},
       "claude-sonnet-4-5-20250929": {"input": 3.0,   "output": 15.0},
       "claude-3-5-haiku-latest":    {"input": 0.80,  "output": 4.0},
   }
   ```

3단계 - 세션 레벨 (누적 비용 관리):
   여러 요청에 걸쳐 총 비용을 추적하고, 글로벌 한도 초과 시 경고 또는 차단한다.
   ```python
   session_cost = 0.0
   SESSION_BUDGET = 10.0  # 세션당 최대 $10

   for event in stream:
       session_cost += estimate_cost(event)
       if session_cost > SESSION_BUDGET:
           process.terminate()
           raise BudgetExceededError(f"세션 비용 한도 초과: ${session_cost:.4f}")
   ```

---

## 6. 구현 단계 로드맵

### Phase 1: 핵심 스트리밍 (S 복잡도, 1-2일)

목표: `claude -p --output-format stream-json`의 출력을 파싱하여 텍스트를 실시간 출력하는 최소 구현

태스크:
- T1.1: 프로젝트 초기화 (Python 패키지 구조, pyproject.toml) [S]
- T1.2: StreamCLI 핵심 클래스 구현 (명령어 조립, subprocess 실행) [S]
- T1.3: NDJSON 파서 구현 (줄 단위 읽기, JSON 파싱, 버퍼링) [S]
- T1.4: 텍스트 스트리밍 제너레이터 구현 (`stream_text()`) [S]
- T1.5: 기본 에러 핸들링 (프로세스 에러, 파싱 에러) [S]

의존 관계: T1.1 -> T1.2 -> T1.3 -> T1.4, T1.5는 T1.3과 병렬

산출물: `stream_claude/` 패키지, `stream_text()` 메서드로 기본 스트리밍 동작

### Phase 2: 이벤트 시스템 + 옵션 지원 (M 복잡도, 2-3일)

목표: 구조화된 이벤트 스트리밍, CLI 옵션 전달, 설정 파일 지원

태스크:
- T2.1: 이벤트 타입 정의 (dataclass: TextEvent, ToolEvent, ErrorEvent 등) [S]
- T2.2: EventRouter 구현 (NDJSON -> 구조화 이벤트 변환) [M]
- T2.3: CLI 옵션 매핑 (model, system_prompt, budget, tools 등) [S]
- T2.4: ConfigManager 구현 (환경변수, 설정 파일 로딩) [M]
- T2.5: OutputFormatter 구현 (text, events, json 형식) [S]

의존 관계: T2.1 -> T2.2, T2.3은 독립, T2.4는 독립, T2.5는 T2.2 이후

산출물: `stream()` 메서드로 구조화 이벤트 스트리밍, 설정 파일 지원

### Phase 3: 에러 핸들링 + 안정성 (M 복잡도, 2-3일)

목표: 타임아웃, 재시도, 비용 추적으로 프로덕션급 안정성 확보

태스크:
- T3.1: ProcessWatchdog 구현 (idle 타임아웃, 전체 타임아웃) [M]
- T3.2: 재시도 로직 구현 (지수 백오프, 최대 재시도 횟수) [M]
- T3.3: 비용 추적 모듈 구현 (토큰 계산, 모델별 가격) [S]
- T3.4: Graceful shutdown 구현 (SIGINT, SIGTERM 처리) [S]
- T3.5: 에러 타입 세분화 (CLINotFound, Auth, Budget, Timeout) [S]

의존 관계: T3.1과 T3.2는 병렬, T3.3은 독립, T3.4는 T3.1 이후, T3.5는 독립

산출물: 타임아웃 보호, 자동 재시도, 비용 모니터링

### Phase 4: CLI 래퍼 + 비동기 지원 (M 복잡도, 2-3일)

목표: 사용자가 직접 호출하는 CLI 도구, 비동기 스트리밍 API

태스크:
- T4.1: CLI 엔트리포인트 구현 (argparse 또는 click) [M]
- T4.2: stdin 파이프 지원 (파이프 입력 -> 프롬프트 결합) [S]
- T4.3: 비동기 스트리밍 구현 (asyncio subprocess) [M]
- T4.4: 출력 색상/포맷팅 (rich 또는 직접 ANSI) [S]
- T4.5: 설치 스크립트 (pip install, 엔트리포인트 등록) [S]

의존 관계: T4.1은 Phase 1-3 완료 후, T4.2는 T4.1과 병렬, T4.3은 독립, T4.4는 T4.1 이후

산출물: `stream-claude` CLI 명령어, `astream()` 비동기 API

### Phase 5: 테스트 + 문서화 (S 복잡도, 1-2일)

목표: 단위 테스트, 통합 테스트, 사용자 문서

태스크:
- T5.1: 단위 테스트 (NDJSONParser, EventRouter, ConfigManager) [M]
- T5.2: 통합 테스트 (실제 Claude CLI 호출, mock subprocess) [M]
- T5.3: 사용 예시 스크립트 작성 (examples/) [S]
- T5.4: README 작성 [S]

의존 관계: T5.1-T5.2는 각 Phase 완료 후 작성 가능, T5.3-T5.4는 Phase 4 완료 후

산출물: 테스트 스위트, 예시 코드, 문서

### 전체 타임라인 요약

| Phase | 이름 | 복잡도 | 예상 기간 | 태스크 수 |
|-------|------|--------|-----------|-----------|
| 1 | 핵심 스트리밍 | S | 1-2일 | 5 (S:5) |
| 2 | 이벤트 + 옵션 | M | 2-3일 | 5 (S:3, M:2) |
| 3 | 에러 + 안정성 | M | 2-3일 | 5 (S:3, M:2) |
| 4 | CLI + 비동기 | M | 2-3일 | 5 (S:3, M:2) |
| 5 | 테스트 + 문서 | S | 1-2일 | 4 (S:2, M:2) |
| **총계** | | | **7-13일** | **24 (S:16, M:8)** |

---

## 7. 가정 및 제약사항

### 가정

- Claude Code CLI v2.1.63 이상이 설치되어 있다.
- Python 3.10 이상 또는 Node.js 20 이상 런타임이 사용 가능하다.
- 인증이 완료되어 있다 (`claude auth login` 또는 `ANTHROPIC_API_KEY`).
- macOS 또는 Linux 환경을 기본으로 한다.
- `stream-json` 출력 형식의 메시지 스키마는 CLI 버전 간에 하위 호환을 유지한다고 가정한다.

### 제약사항

- `stream-json`의 정확한 메시지 스키마가 공식 문서에 완전히 기술되지 않았다. 실제 출력을 분석하여 파서를 구현해야 하며, CLI 업데이트 시 검증이 필요하다.
- subprocess 방식은 동시 요청 시 프로세스 수만큼 리소스를 소비한다. 고빈도 동시 요청에는 접근법 B (SDK 직접 사용)가 더 적합하다.
- Claude Code의 콜드스타트 시간(Node.js 런타임 로딩)으로 인해, 첫 이벤트까지 수 초의 지연이 발생할 수 있다.
- `--input-format stream-json`을 통한 양방향 스트리밍은 문서가 부족하므로 Phase 1에서는 단방향(출력만) 스트리밍으로 한정한다.

---

## 출처

- Claude Code CLI 프로그래밍 사용법 조사 결과: /Users/hoodcat/Projects/docs/research-claude-code-cli-programmatic-usage-20260228.md
- Anthropic API 스트리밍 구현 방법 조사 결과: /Users/hoodcat/Projects/docs/research-anthropic-api-streaming-20260228.md
- Claude Code 공식 문서: https://code.claude.com/docs/en/overview
- Claude Code GitHub: https://github.com/anthropics/claude-code
- Agent SDK 문서: https://docs.claude.com/en/api/agent-sdk/overview
- Anthropic Python SDK: https://github.com/anthropics/anthropic-sdk-python (v0.84.0)
- Anthropic TypeScript SDK: https://github.com/anthropics/anthropic-sdk-typescript (v0.78.0)
- stream-json 문서화 요청: https://github.com/anthropics/claude-code/issues/24594
