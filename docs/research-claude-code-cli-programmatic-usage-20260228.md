# Claude Code CLI 프로그래밍 방식 사용법 조사 결과

> 조사일: 2026-02-28
> Claude Code 버전: 2.1.63
> 공식 문서: https://code.claude.com/docs/en/overview

## 개요

Claude Code CLI는 터미널 기반 에이전틱 코딩 도구로, `-p` (print) 플래그를 사용한 비대화형 모드, stdin/stdout 파이프라인, 스트리밍 JSON 입출력, MCP 서버 연동 등 다양한 프로그래밍 방식 사용을 지원한다. 이 문서는 Claude Code를 프로그램에서 호출하고 자동화하는 모든 방법을 정리한다.

## 상세 내용

### 1. 비대화형(Non-Interactive) 모드: `-p` / `--print`

`-p` 또는 `--print` 플래그는 Claude Code의 핵심 프로그래밍 인터페이스이다. 응답을 출력한 뒤 즉시 종료하여, 스크립트나 파이프라인에서 사용할 수 있다.

```bash
# 기본 사용법
claude -p "이 프로젝트의 구조를 설명해줘"

# 파이프와 결합
cat error.log | claude -p "이 에러 로그를 분석해줘"

# 명령어 출력을 전달
git diff | claude -p "이 변경사항을 리뷰해줘"
```

주요 특성:
- 대화형 UI를 띄우지 않고 결과를 stdout으로 출력
- 워크스페이스 신뢰(trust) 대화상자를 건너뜀 (신뢰하는 디렉토리에서만 사용 권장)
- `--output-format`, `--permission-mode` 등의 옵션과 결합 가능
- `--no-session-persistence` 옵션으로 세션 저장을 비활성화 가능

### 2. 출력 형식 옵션: `--output-format`

`--print` 모드에서만 동작하며 3가지 형식을 지원한다.

#### 2.1 text (기본값)
```bash
claude -p "hello" --output-format text
```
일반 텍스트 응답을 출력한다. 사람이 읽기 좋은 형식이며, 단순 스크립트에 적합하다.

#### 2.2 json (단일 결과)
```bash
claude -p "hello" --output-format json
```
완료 시 전체 결과를 하나의 JSON 객체로 반환한다. 프로그래밍에서 구조화된 결과를 파싱할 때 사용한다.

#### 2.3 stream-json (실시간 스트리밍)
```bash
claude -p "hello" --output-format stream-json
```
NDJSON (Newline-Delimited JSON) 형식으로 실시간 스트리밍 출력한다. 각 줄이 독립적인 JSON 객체이며, 진행 상황을 실시간으로 모니터링할 수 있다. 메시지 유형에는 다음이 포함된다:
- 시스템 메시지 (초기화 정보)
- 어시스턴트 메시지 (텍스트 청크)
- 도구 사용/결과 메시지
- 오류 메시지

`--include-partial-messages` 옵션을 추가하면 부분 메시지 청크도 수신할 수 있다:
```bash
claude -p "hello" --output-format stream-json --include-partial-messages
```

### 3. 입력 형식 옵션: `--input-format`

`--print` 모드에서만 동작하며 2가지 형식을 지원한다.

#### 3.1 text (기본값)
```bash
echo "프롬프트 내용" | claude -p --input-format text
```
stdin에서 일반 텍스트를 읽는다.

#### 3.2 stream-json (양방향 스트리밍)
```bash
claude -p --input-format stream-json --output-format stream-json
```
stdin으로 NDJSON 형식의 구조화된 메시지를 전달한다. 양방향 통신이 가능하며, 다음 용도에 적합하다:
- 멀티턴 대화를 프로그래밍 방식으로 진행
- 권한 요청에 프로그래밍 방식으로 응답
- 실시간 양방향 통합

참고: 이 기능의 정확한 메시지 포맷은 공식 문서에 아직 상세히 기술되지 않았다 (GitHub Issue #24594 참조). Agent SDK의 스트리밍 입력 문서(platform.claude.com/docs/en/agent-sdk/streaming-vs-single-mode)를 참조하면 메시지 형식이 동일할 것으로 예상된다.

`--replay-user-messages` 옵션은 stdin으로 전송한 사용자 메시지를 stdout에 에코한다 (stream-json 양방향 모드에서만 동작).

### 4. Subprocess로 호출하는 방법

#### 4.1 Bash 스크립트
```bash
#!/bin/bash

# 기본 호출
RESULT=$(claude -p "현재 디렉토리의 파일 목록을 알려줘" --output-format text)
echo "$RESULT"

# JSON 출력으로 구조화된 결과 받기
RESULT_JSON=$(claude -p "현재 디렉토리 구조를 JSON으로 설명해줘" --output-format json)
echo "$RESULT_JSON" | jq '.result'

# stdin 파이프
echo "이 코드를 리뷰해줘: $(cat main.py)" | claude -p --output-format text

# 여러 옵션 조합
claude -p "보안 취약점을 찾아줘" \
  --model opus \
  --output-format json \
  --max-budget-usd 1.0 \
  --permission-mode bypassPermissions \
  --allowedTools "Read,Grep,Glob" \
  --system-prompt "당신은 보안 전문가입니다."
```

#### 4.2 Python subprocess
```python
import subprocess
import json

# 기본 텍스트 출력
result = subprocess.run(
    ["claude", "-p", "이 프로젝트를 분석해줘", "--output-format", "text"],
    capture_output=True,
    text=True,
    cwd="/path/to/project"
)
print(result.stdout)

# JSON 출력 파싱
result = subprocess.run(
    ["claude", "-p", "파일 구조를 분석해줘", "--output-format", "json"],
    capture_output=True,
    text=True,
    cwd="/path/to/project"
)
data = json.loads(result.stdout)

# stdin으로 프롬프트 전달
result = subprocess.run(
    ["claude", "-p", "--output-format", "text"],
    input="이 코드를 설명해줘:\n\ndef hello():\n    print('world')\n",
    capture_output=True,
    text=True
)
print(result.stdout)

# 스트리밍 출력 실시간 처리
import subprocess

proc = subprocess.Popen(
    ["claude", "-p", "긴 분석을 수행해줘", "--output-format", "stream-json"],
    stdout=subprocess.PIPE,
    text=True,
    cwd="/path/to/project"
)

for line in proc.stdout:
    line = line.strip()
    if line:
        event = json.loads(line)
        # 이벤트 유형에 따라 처리
        print(event)

proc.wait()
```

#### 4.3 Node.js child_process
```javascript
const { execSync, spawn } = require('child_process');

// 동기 호출 (텍스트 출력)
const result = execSync(
  'claude -p "이 프로젝트를 설명해줘" --output-format text',
  { cwd: '/path/to/project', encoding: 'utf-8' }
);
console.log(result);

// 동기 호출 (JSON 출력)
const jsonResult = execSync(
  'claude -p "파일 목록을 알려줘" --output-format json',
  { cwd: '/path/to/project', encoding: 'utf-8' }
);
const data = JSON.parse(jsonResult);

// 비동기 스트리밍
const child = spawn('claude', [
  '-p', '코드를 분석해줘',
  '--output-format', 'stream-json'
], { cwd: '/path/to/project' });

child.stdout.on('data', (chunk) => {
  const lines = chunk.toString().split('\n').filter(l => l.trim());
  for (const line of lines) {
    try {
      const event = JSON.parse(line);
      console.log('Event:', event);
    } catch (e) {
      // 부분 줄 무시
    }
  }
});

child.on('close', (code) => {
  console.log('Claude exited with code:', code);
});

// stdin으로 프롬프트 전달
const child2 = spawn('claude', ['-p', '--output-format', 'text']);
child2.stdin.write('이 함수를 설명해줘:\nfunction add(a, b) { return a + b; }\n');
child2.stdin.end();

let output = '';
child2.stdout.on('data', (data) => { output += data; });
child2.on('close', () => { console.log(output); });
```

### 5. 주요 CLI 플래그 및 옵션

| 플래그 | 설명 | 예시 |
|--------|------|------|
| `-p, --print` | 비대화형 모드 (필수) | `claude -p "prompt"` |
| `--model <model>` | 사용할 모델 지정 (별칭 또는 전체 ID) | `--model opus`, `--model claude-sonnet-4-6` |
| `--output-format <format>` | 출력 형식 (text, json, stream-json) | `--output-format json` |
| `--input-format <format>` | 입력 형식 (text, stream-json) | `--input-format stream-json` |
| `--system-prompt <prompt>` | 시스템 프롬프트 설정 | `--system-prompt "당신은 전문가입니다"` |
| `--append-system-prompt <prompt>` | 기본 시스템 프롬프트에 추가 | `--append-system-prompt "한국어로 답변"` |
| `--allowedTools <tools...>` | 허용 도구 목록 | `--allowedTools "Bash(git:*) Edit Read"` |
| `--disallowedTools <tools...>` | 차단 도구 목록 | `--disallowedTools "WebSearch WebFetch"` |
| `--tools <tools...>` | 사용 가능 도구 세트 지정 | `--tools "Bash,Read,Glob"` |
| `--max-budget-usd <amount>` | 최대 비용 제한 (-p 모드 전용) | `--max-budget-usd 5.0` |
| `--permission-mode <mode>` | 권한 모드 설정 | `--permission-mode bypassPermissions` |
| `--dangerously-skip-permissions` | 모든 권한 검사 건너뛰기 | 샌드박스 환경에서만 사용 |
| `--json-schema <schema>` | 구조화된 출력 스키마 | `--json-schema '{"type":"object",...}'` |
| `--mcp-config <configs...>` | MCP 서버 설정 파일/JSON | `--mcp-config mcp.json` |
| `--strict-mcp-config` | --mcp-config만 사용 | 다른 MCP 설정 무시 |
| `--session-id <uuid>` | 특정 세션 ID 사용 | `--session-id "uuid-here"` |
| `-c, --continue` | 가장 최근 대화 이어하기 | `claude -p -c "추가 질문"` |
| `-r, --resume <id>` | 특정 세션 재개 | `claude -p -r "session-id"` |
| `--no-session-persistence` | 세션 저장 비활성화 (-p 전용) | 일회성 쿼리에 유용 |
| `--fallback-model <model>` | 과부하 시 대체 모델 (-p 전용) | `--fallback-model sonnet` |
| `--effort <level>` | 추론 노력 수준 | `--effort low`, `--effort high` |
| `--include-partial-messages` | 부분 메시지 포함 (stream-json) | 실시간 타이핑 효과용 |
| `--add-dir <dirs...>` | 추가 디렉토리 접근 허용 | `--add-dir /other/project` |
| `--agent <agent>` | 에이전트 지정 | `--agent reviewer` |
| `--agents <json>` | 커스텀 에이전트 정의 | JSON 객체로 에이전트 인라인 정의 |
| `--settings <file-or-json>` | 추가 설정 파일/JSON | `--settings strict.json` |
| `--verbose` | 상세 모드 | 디버깅용 |
| `-d, --debug [filter]` | 디버그 모드 | `--debug "api,hooks"` |
| `--debug-file <path>` | 디버그 로그를 파일에 기록 | `--debug-file /tmp/claude-debug.log` |
| `-w, --worktree [name]` | git worktree에서 작업 | `--worktree feat-auth` |
| `--betas <betas...>` | 베타 헤더 (API 키 사용자용) | API 키 사용 시만 해당 |

#### 5.1 권한 모드 상세

`--permission-mode` 옵션의 선택지:
- `default` - 기본 동작 (도구 사용 시 사용자에게 확인 요청)
- `acceptEdits` - 파일 편집을 자동 승인
- `plan` - 계획 모드 (실행하지 않고 계획만 제시)
- `dontAsk` - 허용된 도구만 사용, 승인 요청 없이 차단
- `bypassPermissions` - 모든 권한 검사 건너뛰기 (위험)

`--dangerously-skip-permissions`는 `bypassPermissions`와 유사하지만 기본 활성화.
`--allow-dangerously-skip-permissions`는 옵션으로만 활성화 (기본 비활성화).

자동화 환경에서는 `--permission-mode bypassPermissions` 또는 `--dangerously-skip-permissions`를 사용하되, 반드시 샌드박스 환경에서만 사용해야 한다.

#### 5.2 구조화된 출력 (JSON Schema)

`--json-schema` 플래그로 응답의 구조를 강제할 수 있다:
```bash
claude -p "3개의 할일 항목을 만들어줘" --json-schema '{
  "type": "object",
  "properties": {
    "todos": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "title": {"type": "string"},
          "priority": {"type": "string", "enum": ["high", "medium", "low"]}
        },
        "required": ["title", "priority"]
      }
    }
  },
  "required": ["todos"]
}'
```
참고: 첫 호출 시 실패하고 재시도 시 성공하는 콜드스타트 패턴이 보고된 바 있다 (GitHub Issue #23265).

### 6. MCP(Model Context Protocol) 서버 연동

#### 6.1 MCP 서버 추가 (영구 설정)
```bash
# HTTP 서버 추가
claude mcp add --transport http sentry https://mcp.sentry.dev/mcp

# HTTP 서버 (인증 헤더 포함)
claude mcp add --transport http corridor https://app.corridor.dev/api/mcp \
  --header "Authorization: Bearer YOUR_TOKEN"

# stdio 서버 추가 (환경변수 포함)
claude mcp add -e API_KEY=xxx my-server -- npx my-mcp-server

# stdio 서버 (플래그 포함)
claude mcp add my-server -- my-command --some-flag arg1

# Claude Desktop에서 가져오기
claude mcp add-from-claude-desktop

# JSON으로 추가
claude mcp add-json my-server '{"type":"stdio","command":"npx","args":["my-server"]}'

# 서버 목록 확인
claude mcp list

# 서버 상세 확인
claude mcp get my-server

# 서버 제거
claude mcp remove my-server
```

#### 6.2 런타임에 MCP 서버 지정 (`--mcp-config`)
```bash
# JSON 파일로 MCP 설정 전달
claude -p "데이터를 분석해줘" --mcp-config mcp-servers.json

# 여러 MCP 설정
claude -p "종합 분석" --mcp-config sentry.json --mcp-config db.json

# --strict-mcp-config: 지정된 MCP만 사용
claude -p "분석" --mcp-config custom.json --strict-mcp-config
```

mcp-servers.json 파일 형식 예시:
```json
{
  "mcpServers": {
    "my-server": {
      "type": "stdio",
      "command": "npx",
      "args": ["my-mcp-server"],
      "env": {
        "API_KEY": "xxx"
      }
    },
    "http-server": {
      "type": "http",
      "url": "https://example.com/mcp"
    }
  }
}
```

#### 6.3 Claude Code 자체를 MCP 서버로 사용
```bash
claude mcp serve
```
Claude Code를 MCP 서버로 시작하여 다른 MCP 클라이언트에서 Claude Code의 도구를 사용할 수 있다. 디버그 모드(`-d`)와 상세 모드(`--verbose`)를 지원한다.

`ENABLE_CLAUDEAI_MCP_SERVERS=false` 환경변수로 claude.ai MCP 서버 접근을 비활성화할 수 있다.

### 7. 인증 및 API 키 설정

Claude Code는 두 가지 인증 방식을 지원한다.

#### 7.1 Claude.ai 구독 기반 인증 (기본)
```bash
# 로그인 (브라우저 기반 OAuth)
claude auth login

# SSO 로그인
claude auth login --sso

# 이메일 사전 입력
claude auth login --email user@company.com

# 인증 상태 확인
claude auth status

# 로그아웃
claude auth logout

# 장기 토큰 설정 (CI/CD 등 비대화형 환경용)
claude setup-token
```

`claude auth status` 출력 예시:
```json
{
  "loggedIn": true,
  "authMethod": "claude.ai",
  "apiProvider": "firstParty",
  "email": "user@company.com",
  "orgId": "...",
  "orgName": "...",
  "subscriptionType": "max"
}
```

#### 7.2 API 키 기반 인증
환경변수 `ANTHROPIC_API_KEY`를 설정하여 API 키로 직접 인증한다:
```bash
export ANTHROPIC_API_KEY="sk-ant-..."
claude -p "hello"
```

CI/CD 또는 자동화 환경에서 주로 사용한다. API 키 사용 시 `--betas` 플래그로 베타 기능 헤더를 추가할 수 있다.

#### 7.3 SDK 호출자용 환경변수
프로그래밍 방식으로 Claude Code를 호출할 때 계정 정보를 동기적으로 제공하기 위한 환경변수:
- `CLAUDE_CODE_ACCOUNT_UUID` - 계정 UUID
- `CLAUDE_CODE_USER_EMAIL` - 사용자 이메일
- `CLAUDE_CODE_ORGANIZATION_UUID` - 조직 UUID

### 8. 유용한 환경변수

Claude Code는 CLI 플래그 외에도 다양한 환경변수를 통한 설정을 지원한다:

| 환경변수 | 설명 |
|----------|------|
| `ANTHROPIC_API_KEY` | API 키 인증 |
| `CLAUDE_CODE_ACCOUNT_UUID` | 계정 UUID (SDK용) |
| `CLAUDE_CODE_USER_EMAIL` | 사용자 이메일 (SDK용) |
| `CLAUDE_CODE_ORGANIZATION_UUID` | 조직 UUID (SDK용) |
| `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` | 자동 컴팩션 임계값 |
| `MAX_THINKING_TOKENS` | 확장 사고 토큰 예산 |
| `BASH_DEFAULT_TIMEOUT_MS` | Bash 기본 타임아웃 |
| `BASH_MAX_TIMEOUT_MS` | Bash 최대 타임아웃 |
| `CLAUDE_CODE_MAX_OUTPUT_TOKENS` | 최대 출력 토큰 |
| `MAX_MCP_OUTPUT_TOKENS` | MCP 응답 최대 토큰 |
| `ENABLE_CLAUDEAI_MCP_SERVERS` | claude.ai MCP 서버 활성화 (false로 비활성화) |
| `CLAUDE_CODE_SIMPLE` | 최소 모드 (스킬, 메모리, 에이전트, MCP 등 비활성화) |
| `CLAUDE_CODE_DISABLE_1M_CONTEXT` | 1M 컨텍스트 창 비활성화 |
| `CLAUDE_BASH_NO_LOGIN` | 로그인 쉘 건너뛰기 (성능 향상) |
| `CLAUDE_CODE_PLUGIN_GIT_TIMEOUT_MS` | 플러그인 마켓플레이스 git 타임아웃 |

전체 환경변수 목록은 https://code.claude.com/docs/en/settings#environment-variables 참조.

### 9. Agent SDK (TypeScript / Python)

Anthropic은 Claude Code를 프로그래밍 방식으로 통합하기 위한 공식 Agent SDK를 제공한다:

- TypeScript SDK: `@anthropic-ai/claude-code` (npm)
- Python SDK: `claude-agent-sdk` (pip)

Agent SDK 문서:
- 개요: https://docs.claude.com/en/api/agent-sdk/overview
- TypeScript: https://docs.claude.com/en/api/agent-sdk/typescript
- Python: https://docs.claude.com/en/api/agent-sdk/python
- 예시: https://docs.claude.com/en/api/agent-sdk/examples
- 스트리밍 vs 단일 모드: platform.claude.com/docs/en/agent-sdk/streaming-vs-single-mode

Agent SDK는 CLI의 `-p` 모드를 래핑하여 더 풍부한 프로그래밍 인터페이스를 제공한다. SDK에서 제공하는 정보:
- `supportsEffort`, `supportedEffortLevels`, `supportsAdaptiveThinking` 필드로 모델 기능 확인
- 권한 제안(permission suggestions)이 안전 검사 트리거 시 포함
- `PermissionMode` 타입 정의

### 10. Remote Control (원격 제어)

Claude Code 2.1.51부터 `remote-control` 서브커맨드를 통해 외부에서 Claude Code 세션을 제어할 수 있다:
```bash
claude remote-control
```
로컬 환경을 서빙하여 외부 빌드나 통합에서 Claude Code를 제어할 수 있게 한다. 현재 Max 구독자에게 순차 배포 중이다.

### 11. 실전 활용 시나리오

#### 11.1 CI/CD 파이프라인에서 코드 리뷰
```bash
#!/bin/bash
# PR 변경사항을 Claude로 리뷰
DIFF=$(git diff origin/main...HEAD)
REVIEW=$(echo "$DIFF" | claude -p "이 PR의 코드를 리뷰해줘. 보안, 성능, 코드 품질 관점에서 분석해줘." \
  --output-format json \
  --max-budget-usd 2.0 \
  --permission-mode dontAsk \
  --allowedTools "Read,Grep,Glob" \
  --no-session-persistence)
echo "$REVIEW"
```

#### 11.2 자동화된 코드 생성
```bash
# 구조화된 출력으로 코드 생성
claude -p "Express.js REST API 엔드포인트를 만들어줘" \
  --output-format json \
  --json-schema '{"type":"object","properties":{"code":{"type":"string"},"filename":{"type":"string"},"description":{"type":"string"}},"required":["code","filename","description"]}' \
  --permission-mode plan
```

#### 11.3 배치 처리
```bash
#!/bin/bash
# 여러 파일을 순차적으로 분석
for file in src/*.py; do
  echo "Analyzing $file..."
  claude -p "이 파일의 보안 취약점을 찾아줘: $(cat $file)" \
    --output-format json \
    --no-session-persistence \
    --max-budget-usd 0.5 \
    --permission-mode dontAsk
done
```

#### 11.4 커스텀 에이전트로 실행
```bash
# 인라인 에이전트 정의
claude -p "코드를 리뷰해줘" \
  --agents '{"reviewer": {"description": "코드 리뷰어", "prompt": "당신은 시니어 코드 리뷰어입니다. 한국어로 답변하세요."}}' \
  --agent reviewer
```

#### 11.5 Worktree 격리 실행
```bash
# git worktree에서 격리된 작업
claude -p "새 기능을 구현해줘" --worktree feat-new-feature
```

#### 11.6 대화 재개
```bash
# 이전 대화 이어하기 (같은 디렉토리에서)
claude -p -c "이전 작업을 계속해줘"

# 특정 세션 재개
claude -p -r "session-uuid-here" "추가 작업을 해줘"

# 세션 분기 (원본 유지)
claude -p --resume "session-id" --fork-session "다른 방향으로 시도해줘"
```

## 코드 예제

### Python으로 Claude Code 래퍼 클래스 구현

```python
import subprocess
import json
from typing import Optional, Generator

class ClaudeCode:
    """Claude Code CLI 프로그래밍 래퍼"""

    def __init__(
        self,
        model: str = "sonnet",
        cwd: str = ".",
        system_prompt: Optional[str] = None,
        max_budget_usd: Optional[float] = None,
        allowed_tools: Optional[list[str]] = None,
    ):
        self.model = model
        self.cwd = cwd
        self.system_prompt = system_prompt
        self.max_budget_usd = max_budget_usd
        self.allowed_tools = allowed_tools

    def _build_cmd(self, prompt: str, output_format: str = "text") -> list[str]:
        cmd = ["claude", "-p", prompt, "--model", self.model, "--output-format", output_format]
        if self.system_prompt:
            cmd += ["--system-prompt", self.system_prompt]
        if self.max_budget_usd:
            cmd += ["--max-budget-usd", str(self.max_budget_usd)]
        if self.allowed_tools:
            cmd += ["--allowedTools"] + self.allowed_tools
        cmd += ["--permission-mode", "dontAsk", "--no-session-persistence"]
        return cmd

    def ask(self, prompt: str) -> str:
        """텍스트 응답 반환"""
        cmd = self._build_cmd(prompt, "text")
        result = subprocess.run(cmd, capture_output=True, text=True, cwd=self.cwd)
        if result.returncode != 0:
            raise RuntimeError(f"Claude Code error: {result.stderr}")
        return result.stdout

    def ask_json(self, prompt: str) -> dict:
        """JSON 응답 반환"""
        cmd = self._build_cmd(prompt, "json")
        result = subprocess.run(cmd, capture_output=True, text=True, cwd=self.cwd)
        if result.returncode != 0:
            raise RuntimeError(f"Claude Code error: {result.stderr}")
        return json.loads(result.stdout)

    def ask_stream(self, prompt: str) -> Generator[dict, None, None]:
        """스트리밍 이벤트를 yield"""
        cmd = self._build_cmd(prompt, "stream-json")
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, cwd=self.cwd)
        for line in proc.stdout:
            line = line.strip()
            if line:
                yield json.loads(line)
        proc.wait()
        if proc.returncode != 0:
            raise RuntimeError(f"Claude Code exited with code {proc.returncode}")

# 사용 예시
claude = ClaudeCode(
    model="sonnet",
    cwd="/path/to/project",
    system_prompt="한국어로 답변하세요.",
    max_budget_usd=1.0,
    allowed_tools=["Read", "Grep", "Glob"],
)

# 텍스트 응답
answer = claude.ask("이 프로젝트의 아키텍처를 설명해줘")
print(answer)

# 스트리밍
for event in claude.ask_stream("코드를 상세히 분석해줘"):
    print(event)
```

### Node.js/TypeScript로 Claude Code 래퍼 구현

```typescript
import { execSync, spawn, ChildProcess } from 'child_process';

interface ClaudeCodeOptions {
  model?: string;
  cwd?: string;
  systemPrompt?: string;
  maxBudgetUsd?: number;
  allowedTools?: string[];
  permissionMode?: 'default' | 'acceptEdits' | 'bypassPermissions' | 'dontAsk' | 'plan';
}

class ClaudeCode {
  private options: Required<ClaudeCodeOptions>;

  constructor(options: ClaudeCodeOptions = {}) {
    this.options = {
      model: options.model ?? 'sonnet',
      cwd: options.cwd ?? '.',
      systemPrompt: options.systemPrompt ?? '',
      maxBudgetUsd: options.maxBudgetUsd ?? 0,
      allowedTools: options.allowedTools ?? [],
      permissionMode: options.permissionMode ?? 'dontAsk',
    };
  }

  private buildArgs(prompt: string, outputFormat: string): string[] {
    const args = ['-p', prompt, '--model', this.options.model, '--output-format', outputFormat];
    if (this.options.systemPrompt) args.push('--system-prompt', this.options.systemPrompt);
    if (this.options.maxBudgetUsd > 0) args.push('--max-budget-usd', String(this.options.maxBudgetUsd));
    if (this.options.allowedTools.length > 0) args.push('--allowedTools', ...this.options.allowedTools);
    args.push('--permission-mode', this.options.permissionMode, '--no-session-persistence');
    return args;
  }

  ask(prompt: string): string {
    const args = this.buildArgs(prompt, 'text');
    return execSync(`claude ${args.map(a => `"${a}"`).join(' ')}`, {
      cwd: this.options.cwd,
      encoding: 'utf-8',
    });
  }

  askJson(prompt: string): Record<string, unknown> {
    const args = this.buildArgs(prompt, 'json');
    const result = execSync(`claude ${args.map(a => `"${a}"`).join(' ')}`, {
      cwd: this.options.cwd,
      encoding: 'utf-8',
    });
    return JSON.parse(result);
  }

  askStream(prompt: string, onEvent: (event: Record<string, unknown>) => void): Promise<void> {
    return new Promise((resolve, reject) => {
      const args = this.buildArgs(prompt, 'stream-json');
      const child = spawn('claude', args, { cwd: this.options.cwd });
      let buffer = '';

      child.stdout.on('data', (chunk: Buffer) => {
        buffer += chunk.toString();
        const lines = buffer.split('\n');
        buffer = lines.pop() ?? '';
        for (const line of lines) {
          if (line.trim()) {
            try { onEvent(JSON.parse(line)); }
            catch { /* skip partial lines */ }
          }
        }
      });

      child.on('close', (code) => {
        if (code === 0) resolve();
        else reject(new Error(`Claude Code exited with code ${code}`));
      });
    });
  }
}

// 사용 예시
const claude = new ClaudeCode({
  model: 'sonnet',
  cwd: '/path/to/project',
  systemPrompt: '한국어로 답변하세요.',
  maxBudgetUsd: 1.0,
  allowedTools: ['Read', 'Grep', 'Glob'],
});

// 텍스트 응답
const answer = claude.ask('이 프로젝트를 설명해줘');
console.log(answer);

// 스트리밍
await claude.askStream('코드를 분석해줘', (event) => {
  console.log('Event:', event);
});
```

## 주요 포인트

- `-p` (print) 모드가 모든 프로그래밍 사용의 기본이다. 이 플래그 없이는 대화형 TUI가 시작된다.
- `--output-format stream-json`은 실시간 처리에, `json`은 최종 결과 파싱에, `text`는 단순 스크립트에 적합하다.
- `--permission-mode`와 `--allowedTools`를 조합하면 자동화 환경에서 안전하게 도구 사용 범위를 제한할 수 있다.
- `--max-budget-usd`로 비용을 제한하고, `--no-session-persistence`로 일회성 쿼리의 디스크 사용을 줄일 수 있다.
- `--input-format stream-json`을 통한 양방향 스트리밍은 가장 강력하지만, 공식 문서가 아직 부족하다 (Agent SDK 문서 참조 필요).
- MCP 서버는 `--mcp-config`으로 런타임에 주입하거나, `claude mcp add`로 영구 등록할 수 있다.
- Agent SDK (TypeScript/Python)는 CLI를 래핑한 고수준 프로그래밍 인터페이스로, 프로덕션 통합에 권장된다.
- `--json-schema`로 구조화된 출력을 강제할 수 있지만, 콜드스타트 이슈가 보고된 바 있다.

## 출처

- Claude Code 공식 README: https://github.com/anthropics/claude-code
- 공식 문서: https://code.claude.com/docs/en/overview
- CLI 레퍼런스: https://code.claude.com/docs/en/cli-reference
- Headless 모드 문서: https://code.claude.com/docs/en/headless
- 설정 문서: https://code.claude.com/docs/en/settings
- Agent SDK 개요: https://docs.claude.com/en/api/agent-sdk/overview
- Agent SDK TypeScript: https://docs.claude.com/en/api/agent-sdk/typescript
- Agent SDK Python: https://docs.claude.com/en/api/agent-sdk/python
- Agent SDK 스트리밍: platform.claude.com/docs/en/agent-sdk/streaming-vs-single-mode
- stream-json 문서화 요청 이슈: https://github.com/anthropics/claude-code/issues/24594
- 환경변수 문서화 요청 이슈: https://github.com/anthropics/claude-code/issues/20244
- JSON Schema 콜드스타트 이슈: https://github.com/anthropics/claude-code/issues/23265
- 플러그인 문서: https://docs.claude.com/en/docs/claude-code/plugins
- CHANGELOG: https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md
- `claude --help` 출력 (v2.1.63, 2026-02-28 직접 확인)
