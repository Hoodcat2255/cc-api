# Anthropic API 스트리밍 구현 방법 조사 결과

> 조사일: 2026-02-28
> Python SDK 버전: v0.84.0 (2026-02-25)
> TypeScript SDK 버전: v0.78.0 (2026-02-19)

## 개요

Anthropic Messages API는 SSE(Server-Sent Events) 기반 스트리밍을 지원하며, 요청 시 `stream: true` 옵션을 설정하면 응답이 실시간으로 전달된다. Python SDK와 TypeScript SDK 모두 저수준(raw) 스트리밍과 고수준 헬퍼를 제공하여, 텍스트 델타, thinking 블록, tool use 입력 JSON 등을 점진적으로 처리할 수 있다. 최신 모델(claude-opus-4-6, claude-sonnet-4-5-20250929)과 호환되며, extended thinking, web search, citations 등의 최신 기능도 스트리밍을 지원한다.

## 상세 내용

### 1. Messages API 스트리밍 엔드포인트

HTTP API에서 스트리밍을 사용하려면 `POST /v1/messages` 요청 바디에 `"stream": true`를 추가한다.

```
POST https://api.anthropic.com/v1/messages
Content-Type: application/json
x-api-key: YOUR_API_KEY
anthropic-version: 2023-06-01

{
  "model": "claude-sonnet-4-5-20250929",
  "max_tokens": 1024,
  "stream": true,
  "messages": [
    {"role": "user", "content": "Hello, Claude"}
  ]
}
```

응답은 `Content-Type: text/event-stream`으로 반환되며, SSE 형식으로 이벤트가 순차적으로 전달된다.

### 2. SSE(Server-Sent Events) 프로토콜 상세

각 이벤트는 `event:` 타입 라인과 `data:` JSON 페이로드 라인으로 구성된다.

#### 이벤트 순서 (정상 흐름)

```
event: message_start
data: {"type":"message_start","message":{"id":"msg_...","type":"message","role":"assistant","content":[],"model":"claude-sonnet-4-5-20250929","stop_reason":null,"stop_sequence":null,"usage":{"input_tokens":25,"output_tokens":1}}}

event: content_block_start
data: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}

event: content_block_delta
data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"Hello"}}

event: content_block_delta
data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"!"}}

event: content_block_stop
data: {"type":"content_block_stop","index":0}

event: message_delta
data: {"type":"message_delta","delta":{"stop_reason":"end_turn","stop_sequence":null},"usage":{"output_tokens":15}}

event: message_stop
data: {"type":"message_stop"}
```

#### 6가지 SSE 이벤트 타입

| 이벤트 | 설명 | 주요 필드 |
|--------|------|-----------|
| `message_start` | 메시지 시작. 메타데이터 포함 | `message` (id, model, role, usage) |
| `content_block_start` | 콘텐츠 블록 시작 | `index`, `content_block` (type: text/thinking/tool_use 등) |
| `content_block_delta` | 콘텐츠 블록의 점진적 업데이트 | `index`, `delta` (type별 상이) |
| `content_block_stop` | 콘텐츠 블록 완료 | `index` |
| `message_delta` | 메시지 수준 업데이트 | `delta` (stop_reason, stop_sequence), `usage` |
| `message_stop` | 메시지 완료 | (없음) |

#### content_block_delta의 delta 타입들

| delta.type | 발생 조건 | 주요 필드 |
|------------|-----------|-----------|
| `text_delta` | text 블록 | `text` |
| `thinking_delta` | thinking 블록 (extended thinking 활성화 시) | `thinking` |
| `signature_delta` | thinking 블록 서명 | `signature` |
| `input_json_delta` | tool_use 블록 | `partial_json` |
| `citations_delta` | citations 활성화 시 | `citation` |

### 3. Python SDK 스트리밍 사용법

Python SDK (anthropic v0.84.0)는 두 가지 스트리밍 접근법을 제공한다.

#### 3-1. 저수준: `client.messages.create(stream=True)`

Raw SSE 이벤트를 직접 순회한다. 메모리 효율적이지만 메시지 누적(accumulation)은 직접 해야 한다.

```python
import anthropic

client = anthropic.Anthropic()

# 동기 방식
with client.messages.create(
    model="claude-sonnet-4-5-20250929",
    max_tokens=1024,
    stream=True,
    messages=[{"role": "user", "content": "Hello, Claude"}],
) as stream:
    for event in stream:
        if event.type == "content_block_delta":
            if event.delta.type == "text_delta":
                print(event.delta.text, end="", flush=True)
```

반환 타입: `Stream[RawMessageStreamEvent]` (동기) / `AsyncStream[RawMessageStreamEvent]` (비동기)

Raw 이벤트 타입 (`RawMessageStreamEvent`):
- `RawMessageStartEvent`
- `RawMessageDeltaEvent`
- `RawMessageStopEvent`
- `RawContentBlockStartEvent`
- `RawContentBlockDeltaEvent`
- `RawContentBlockStopEvent`

#### 3-2. 고수준: `client.messages.stream()` 컨텍스트 매니저

메시지를 자동 누적하고, 파싱된 고수준 이벤트를 제공한다.

**동기 방식:**

```python
import anthropic

client = anthropic.Anthropic()

with client.messages.stream(
    model="claude-sonnet-4-5-20250929",
    max_tokens=1024,
    messages=[{"role": "user", "content": "Hello, Claude"}],
) as stream:
    for event in stream:
        if event.type == "text":
            print(event.text, end="", flush=True)
        elif event.type == "content_block_stop":
            print()
            print("content block:", event.content_block)

    # 누적된 최종 메시지 접근
    message = stream.get_final_message()
    print(f"Total output tokens: {message.usage.output_tokens}")
```

**비동기 방식:**

```python
import asyncio
from anthropic import AsyncAnthropic

client = AsyncAnthropic()

async def main():
    async with client.messages.stream(
        model="claude-sonnet-4-5-20250929",
        max_tokens=1024,
        messages=[{"role": "user", "content": "Hello, Claude"}],
    ) as stream:
        async for event in stream:
            if event.type == "text":
                print(event.text, end="", flush=True)

        message = await stream.get_final_message()

asyncio.run(main())
```

#### 고수준 스트림 이벤트 타입 (Python SDK)

`MessageStream`이 제공하는 파싱된 이벤트:

| 이벤트 타입 | 클래스 | 주요 속성 |
|-------------|--------|-----------|
| `text` | `TextEvent` | `text` (델타), `snapshot` (누적 텍스트) |
| `thinking` | `ThinkingEvent` | `thinking` (델타), `snapshot` (누적 thinking) |
| `signature` | `SignatureEvent` | `signature` |
| `input_json` | `InputJsonEvent` | `partial_json` (델타), `snapshot` (파싱된 객체) |
| `citation` | `CitationEvent` | `citation` (새 인용), `snapshot` (전체 인용 목록) |
| `content_block_start` | `RawContentBlockStartEvent` | `index`, `content_block` |
| `content_block_delta` | `RawContentBlockDeltaEvent` | `index`, `delta` |
| `content_block_stop` | `ParsedContentBlockStopEvent` | `index`, `content_block` (완성된 블록) |
| `message_start` | `RawMessageStartEvent` | `message` |
| `message_delta` | `RawMessageDeltaEvent` | `delta`, `usage` |
| `message_stop` | `ParsedMessageStopEvent` | `message` (최종 누적 메시지) |

#### MessageStream / AsyncMessageStream 주요 메서드

- `text_stream`: 텍스트 델타만 순회하는 이터레이터
- `get_final_message()`: 전체 스트림 소비 후 누적 메시지 반환
- `get_final_text()`: 모든 text 블록의 텍스트를 결합하여 반환
- `until_done()`: 스트림 완전 소비 대기
- `current_message_snapshot`: 현재까지 누적된 메시지 스냅샷
- `close()`: 연결 해제
- `response`: 기저 httpx.Response 객체
- `request_id`: 요청 ID (응답 헤더에서)

#### 텍스트만 빠르게 스트리밍

```python
with client.messages.stream(
    model="claude-sonnet-4-5-20250929",
    max_tokens=1024,
    messages=[{"role": "user", "content": "Tell me a story"}],
) as stream:
    for text in stream.text_stream:
        print(text, end="", flush=True)
```

#### Extended Thinking 스트리밍

```python
with client.messages.stream(
    model="claude-sonnet-4-5-20250929",
    max_tokens=3200,
    thinking={"type": "enabled", "budget_tokens": 1600},
    messages=[{"role": "user", "content": "Solve this puzzle..."}],
) as stream:
    thinking_state = "not-started"
    for event in stream:
        if event.type == "thinking":
            if thinking_state == "not-started":
                print("Thinking:")
                thinking_state = "started"
            print(event.thinking, end="", flush=True)
        elif event.type == "text":
            if thinking_state != "finished":
                print("\n\nResponse:")
                thinking_state = "finished"
            print(event.text, end="", flush=True)
```

#### Tool Use 스트리밍

```python
async with client.messages.stream(
    model="claude-sonnet-4-5-20250929",
    max_tokens=1024,
    tools=[{
        "name": "get_weather",
        "description": "Get weather",
        "input_schema": {
            "type": "object",
            "properties": {"location": {"type": "string"}},
            "required": ["location"],
        },
    }],
    messages=[{"role": "user", "content": "What is the weather in SF?"}],
) as stream:
    async for event in stream:
        if event.type == "input_json":
            print(f"delta: {event.partial_json}")
            print(f"snapshot: {event.snapshot}")
```

#### Web Search 스트리밍 (Beta)

```python
async with client.beta.messages.stream(
    model="claude-sonnet-4-5-20250929",
    max_tokens=1024,
    messages=[{"role": "user", "content": "What's the latest news?"}],
    tools=[{"name": "web_search", "type": "web_search_20250305"}],
) as stream:
    async for chunk in stream:
        if chunk.type == "content_block_delta" and chunk.delta.type == "text_delta":
            print(chunk.delta.text, end="", flush=True)
        elif chunk.type == "content_block_start" and chunk.content_block.type == "web_search_tool_result":
            print("\n[Web search started...]")
        elif chunk.type == "content_block_stop" and chunk.content_block.type == "web_search_tool_result":
            print("[Web search completed]")
```

### 4. TypeScript/Node.js SDK 스트리밍 사용법

TypeScript SDK (v0.78.0)도 두 가지 접근법을 제공한다.

#### 4-1. 저수준: `client.messages.create({ stream: true })`

Raw SSE 이벤트의 async iterable을 반환한다. 메모리 효율적.

```typescript
import Anthropic from '@anthropic-ai/sdk';

const client = new Anthropic();

const stream = await client.messages.create({
  model: 'claude-sonnet-4-5-20250929',
  stream: true,
  max_tokens: 1024,
  messages: [{ role: 'user', content: 'Hello, Claude' }],
});

for await (const event of stream) {
  if (event.type === 'content_block_delta' && event.delta.type === 'text_delta') {
    process.stdout.write(event.delta.text);
  }
}
```

스트림 취소: `break`로 루프 탈출 또는 `stream.controller.abort()` 호출.

#### 4-2. 고수준: `client.messages.stream()`

`MessageStream` 객체를 반환하며, 이벤트 핸들러와 누적 기능을 제공한다.

```typescript
import Anthropic from '@anthropic-ai/sdk';

const client = new Anthropic();

const stream = client.messages
  .stream({
    model: 'claude-sonnet-4-5-20250929',
    max_tokens: 1024,
    messages: [{ role: 'user', content: 'Hello, Claude' }],
  })
  .on('text', (text) => {
    process.stdout.write(text);
  })
  .on('message', (message) => {
    console.log('\nDone!', message.usage);
  });

const finalMessage = await stream.finalMessage();
```

#### MessageStream 이벤트 핸들러 (TypeScript)

| 이벤트 | 콜백 시그니처 | 설명 |
|--------|-------------|------|
| `connect` | `() => void` | API 연결 수립 |
| `streamEvent` | `(event: MessageStreamEvent, snapshot: Message) => void` | 모든 SSE 이벤트 + 누적 스냅샷 |
| `text` | `(textDelta: string, textSnapshot: string) => void` | 텍스트 델타 |
| `thinking` | `(thinkingDelta: string) => void` | Thinking 델타 |
| `inputJson` | `(partialJson: string, jsonSnapshot: unknown) => void` | Tool use JSON 델타 |
| `message` | `(message: Message) => void` | 메시지 스트리밍 완료 (message_stop) |
| `contentBlock` | `(content: ContentBlock) => void` | 콘텐츠 블록 완료 (content_block_stop) |
| `finalMessage` | `(message: Message) => void` | 최종 메시지 (message 이벤트 이후) |
| `error` | `(error: AnthropicError) => void` | 에러 발생 |
| `abort` | `(error: APIUserAbortError) => void` | 스트림 중단 |
| `end` | `() => void` | 스트림 종료 (마지막 이벤트) |

#### MessageStream 주요 메서드 (TypeScript)

- `abort()`: 스트림 및 네트워크 요청 중단
- `await done()`: 스트림 완료 대기 (빈 Promise)
- `currentMessage`: 현재 누적 메시지 (또는 undefined)
- `await finalMessage()`: 최종 메시지 Promise
- `await finalText()`: 최종 텍스트 Promise
- `messages`: 대화 내 모든 메시지 배열 (mutable)
- `controller`: AbortController 인스턴스

#### Extended Thinking 스트리밍 (TypeScript)

```typescript
const stream = client.messages
  .stream({
    model: 'claude-sonnet-4-5-20250929',
    max_tokens: 3200,
    thinking: { type: 'enabled', budget_tokens: 1600 },
    messages: [{ role: 'user', content: 'Create a haiku about Anthropic.' }],
  })
  .on('thinking', (thinking) => {
    process.stdout.write(thinking);
  })
  .on('text', (text) => {
    process.stdout.write(text);
  });

const finalMessage = await stream.finalMessage();
```

#### Tool Use 스트리밍 (TypeScript)

```typescript
const stream = client.messages
  .stream({
    model: 'claude-sonnet-4-5-20250929',
    max_tokens: 1024,
    tools: [{
      name: 'get_weather',
      description: 'Get weather at a location',
      input_schema: {
        type: 'object',
        properties: { location: { type: 'string' } },
        required: ['location'],
      },
    }],
    messages: [{ role: 'user', content: 'What is the weather in SF?' }],
  })
  .on('inputJson', (delta, snapshot) => {
    console.log(`delta: ${delta}`);
    console.log(`snapshot:`, snapshot);
  });

await stream.done();
```

### 5. Token 사용량 추적

스트리밍 중 토큰 사용량은 두 시점에서 전달된다:

1. **`message_start` 이벤트**: `message.usage.input_tokens`에 입력 토큰 수 포함
2. **`message_delta` 이벤트**: `usage.output_tokens`에 최종 출력 토큰 수 포함

```python
# Python - 스트리밍 후 사용량 확인
with client.messages.stream(...) as stream:
    for event in stream:
        pass  # 스트림 소비

    message = stream.get_final_message()
    print(f"Input tokens: {message.usage.input_tokens}")
    print(f"Output tokens: {message.usage.output_tokens}")
    print(f"Cache creation tokens: {message.usage.cache_creation_input_tokens}")
    print(f"Cache read tokens: {message.usage.cache_read_input_tokens}")

    # Web search 사용 시
    if message.usage.server_tool_use:
        print(f"Web search requests: {message.usage.server_tool_use.web_search_requests}")
```

```typescript
// TypeScript - 스트리밍 후 사용량 확인
const message = await stream.finalMessage();
console.log(message.usage);
// { input_tokens: 25, output_tokens: 150, cache_creation_input_tokens: 0, cache_read_input_tokens: 0 }
```

SDK의 `accumulate_event` 함수는 `message_delta` 이벤트에서 다음 필드를 업데이트한다:
- `output_tokens` (항상)
- `input_tokens` (있는 경우)
- `cache_creation_input_tokens` (있는 경우)
- `cache_read_input_tokens` (있는 경우)
- `server_tool_use` (있는 경우)

### 6. 에러 핸들링과 재시도 전략

#### API 에러 타입

| HTTP 상태 | 에러 타입 | 설명 |
|-----------|-----------|------|
| 400 | `InvalidRequestError` | 잘못된 요청 파라미터 |
| 401 | `AuthenticationError` | 인증 실패 |
| 403 | `PermissionError` | 권한 없음 |
| 404 | `NotFoundError` | 리소스 없음 |
| 429 | `RateLimitError` | 속도 제한 초과 |
| 500 | `APIError` (내부 서버 오류) | 서버 에러 |
| 529 | `OverloadedError` | API 과부하 |

#### Python SDK 에러 핸들링

```python
import anthropic

client = anthropic.Anthropic()

try:
    with client.messages.stream(
        model="claude-sonnet-4-5-20250929",
        max_tokens=1024,
        messages=[{"role": "user", "content": "Hello"}],
    ) as stream:
        for event in stream:
            if event.type == "text":
                print(event.text, end="", flush=True)
except anthropic.APIConnectionError as e:
    print(f"Connection error: {e}")
except anthropic.RateLimitError as e:
    print(f"Rate limited. Retry after: {e.response.headers.get('retry-after')}")
except anthropic.APIStatusError as e:
    print(f"API error {e.status_code}: {e.message}")
```

#### TypeScript SDK 에러 핸들링

```typescript
import Anthropic from '@anthropic-ai/sdk';

const client = new Anthropic();

try {
  const stream = client.messages
    .stream({ ... })
    .on('error', (error) => {
      console.error('Stream error:', error);
    });

  for await (const event of stream) {
    // process events
  }
} catch (error) {
  if (error instanceof Anthropic.RateLimitError) {
    console.log('Rate limited, retry after:', error.headers?.['retry-after']);
  } else if (error instanceof Anthropic.APIConnectionError) {
    console.log('Connection failed:', error.message);
  }
}
```

#### 자동 재시도

두 SDK 모두 기본적으로 특정 에러에 대해 자동 재시도를 수행한다:
- 429 (Rate Limit), 500+, 연결 에러에 대해 최대 2회 재시도 (기본값)
- 지수 백오프(exponential backoff) 적용

```python
# Python - 재시도 횟수 설정
client = anthropic.Anthropic(max_retries=5)

# 요청별 재시도 오버라이드
with client.messages.stream(
    max_tokens=1024,
    messages=[{"role": "user", "content": "Hello"}],
    model="claude-sonnet-4-5-20250929",
    max_retries=0,  # 이 요청만 재시도 비활성화
) as stream:
    pass
```

```typescript
// TypeScript - 재시도 횟수 설정
const client = new Anthropic({ maxRetries: 5 });
```

#### 알려진 스트리밍 이슈 및 대응

1. **스트림 무한 대기 (Idle Hang)**: 서버가 SSE 이벤트 전송을 중단하면 클라이언트가 무한 대기 (GitHub Issue #867). SDK에 idle timeout이 아직 없으므로 외부 타임아웃 메커니즘 필요.

   ```python
   import asyncio

   async def stream_with_timeout():
       async with client.messages.stream(...) as stream:
           async for event in stream:
               # asyncio.wait_for로 감싸거나 별도 타이머 구현
               pass
   ```

2. **message_stop 없이 스트림 종료**: 대용량 tool_use JSON 페이로드에서 발생 가능 (Issue #842). 스트림 종료 시 `message_stop` 이벤트 수신 여부를 확인하는 방어적 코드 권장.

3. **content_block_delta 역직렬화 오류**: 간헐적으로 발생 (Issue #941). SDK 최신 버전에서 수정 진행 중.

4. **IndexError** (Python, Issue #1192): 스트리밍 중 `current_snapshot.content`에서 간헐적 인덱스 오류. 재현 어려움, SDK 팀 조사 중.

5. **Tool + Streaming 첫 토큰 지연**: Claude 모델 특성상 tool use와 함께 스트리밍 시 첫 콘텐츠 도착까지 4-5초 소요 가능 (OpenAI 대비 느림, Issue #529).

### 7. Rate Limiting 및 동시 연결

#### Rate Limit 구조

Anthropic API는 다층 속도 제한을 적용한다:
- **RPM (Requests Per Minute)**: 분당 요청 수
- **TPM (Tokens Per Minute)**: 분당 토큰 수 (입력 + 출력)
- **TPD (Tokens Per Day)**: 일일 토큰 수

스트리밍 요청은 비스트리밍과 동일한 rate limit을 소비한다. 스트리밍이라고 rate limit이 다르지 않다.

#### Rate Limit 응답 헤더

```
anthropic-ratelimit-requests-limit: 1000
anthropic-ratelimit-requests-remaining: 999
anthropic-ratelimit-requests-reset: 2026-02-28T12:00:00Z
anthropic-ratelimit-tokens-limit: 80000
anthropic-ratelimit-tokens-remaining: 79500
anthropic-ratelimit-tokens-reset: 2026-02-28T12:00:00Z
retry-after: 30
```

#### 동시 연결

- 스트리밍 요청도 동시 연결 수에 포함된다
- Tier에 따라 동시 요청 수 제한이 다르다
- 장시간 스트리밍 연결은 동시 연결 슬롯을 오래 점유하므로 주의

#### 동시 스트리밍 패턴

```python
import asyncio
from anthropic import AsyncAnthropic

client = AsyncAnthropic()

async def stream_query(prompt: str):
    async with client.messages.stream(
        model="claude-sonnet-4-5-20250929",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        result = await stream.get_final_text()
        return result

async def main():
    # 동시 스트리밍 (rate limit 고려하여 세마포어 사용)
    semaphore = asyncio.Semaphore(5)  # 최대 5개 동시 요청

    async def limited_stream(prompt):
        async with semaphore:
            return await stream_query(prompt)

    results = await asyncio.gather(
        limited_stream("Question 1"),
        limited_stream("Question 2"),
        limited_stream("Question 3"),
    )
```

### 8. 최신 모델 관련 사항

#### 현재 사용 가능한 주요 모델 (2026-02)

| 모델 | ID | 비고 |
|------|-----|------|
| Claude Opus 4.6 | `claude-opus-4-6` | 최신 플래그십 |
| Claude Opus 4 | `claude-opus-4-20250514` | |
| Claude Sonnet 4.5 | `claude-sonnet-4-5-20250929` | SDK 예제 기본 모델 |
| Claude Sonnet 4 | `claude-sonnet-4-20250514` | |
| Claude Haiku 3.5 | `claude-3-5-haiku-latest` | 경량 모델 |

#### Extended Thinking 스트리밍

- `thinking` 파라미터: `{"type": "enabled", "budget_tokens": N}`
- 스트리밍 시 `thinking` 이벤트와 `text` 이벤트가 순차 발생
- thinking 블록에 `signature_delta`가 추가됨 (무결성 검증용)
- Opus 4.6 이슈: `BetaCompactionBlock`이 `ParsedBetaTextBlock`으로 잘못 역직렬화되는 버그 보고됨 (Issue #1175)

#### Adaptive Thinking (Opus 4.6)

- Opus 4.6에서 adaptive thinking 사용 시 중복 text 블록 발생 가능 (text -> think -> text 패턴, Issue #1162)
- API 수준의 이슈로, SDK에서 별도 처리 필요할 수 있음

### 9. 저수준 vs 고수준 비교

| 항목 | `create(stream=True)` | `.stream()` |
|------|----------------------|-------------|
| 메모리 사용 | 낮음 (누적 없음) | 높음 (메시지 누적) |
| 이벤트 타입 | Raw SSE 이벤트만 | 파싱된 고수준 이벤트 |
| 메시지 누적 | 수동 | 자동 (`get_final_message()`) |
| 텍스트 스트림 | 수동 필터링 | `text_stream` 속성 |
| JSON 파싱 | 수동 | 자동 (`snapshot` 제공) |
| 이벤트 핸들러 | 없음 | `.on()` 메서드 (TS) |
| 사용 권장 | 메모리 제약, 커스텀 처리 | 일반적인 사용 |

## 코드 예제: 완전한 스트리밍 핸들러

### Python - 프로덕션급 스트리밍 핸들러

```python
import asyncio
import anthropic
from anthropic import AsyncAnthropic

async def robust_stream(
    client: AsyncAnthropic,
    messages: list,
    model: str = "claude-sonnet-4-5-20250929",
    max_tokens: int = 4096,
    max_retries: int = 3,
    timeout_seconds: float = 300,
):
    """프로덕션급 스트리밍 핸들러 (타임아웃, 에러 핸들링 포함)"""
    for attempt in range(max_retries):
        try:
            async with asyncio.timeout(timeout_seconds):
                async with client.messages.stream(
                    model=model,
                    max_tokens=max_tokens,
                    messages=messages,
                ) as stream:
                    full_text = []
                    async for event in stream:
                        if event.type == "text":
                            full_text.append(event.text)
                            yield event.text
                        elif event.type == "thinking":
                            pass  # thinking은 로깅만
                        elif event.type == "content_block_stop":
                            pass

                    # 사용량 로깅
                    message = await stream.get_final_message()
                    print(f"Usage: in={message.usage.input_tokens}, out={message.usage.output_tokens}")
                    return

        except asyncio.TimeoutError:
            print(f"Timeout on attempt {attempt + 1}")
            if attempt == max_retries - 1:
                raise
        except anthropic.RateLimitError as e:
            wait = int(e.response.headers.get("retry-after", 30))
            print(f"Rate limited, waiting {wait}s")
            await asyncio.sleep(wait)
        except anthropic.APIConnectionError:
            print(f"Connection error on attempt {attempt + 1}")
            if attempt == max_retries - 1:
                raise
            await asyncio.sleep(2 ** attempt)
```

### TypeScript - 프로덕션급 스트리밍 핸들러

```typescript
import Anthropic from '@anthropic-ai/sdk';

async function* robustStream(
  client: Anthropic,
  messages: Anthropic.MessageParam[],
  options: {
    model?: string;
    maxTokens?: number;
    maxRetries?: number;
    timeoutMs?: number;
  } = {},
): AsyncGenerator<string> {
  const {
    model = 'claude-sonnet-4-5-20250929',
    maxTokens = 4096,
    maxRetries = 3,
    timeoutMs = 300000,
  } = options;

  for (let attempt = 0; attempt < maxRetries; attempt++) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);

    try {
      const stream = client.messages
        .stream(
          { model, max_tokens: maxTokens, messages },
          { signal: controller.signal },
        )
        .on('error', (err) => console.error('Stream error:', err));

      for await (const event of stream) {
        if (event.type === 'content_block_delta' && event.delta.type === 'text_delta') {
          yield event.delta.text;
        }
      }

      const message = await stream.finalMessage();
      console.log('Usage:', message.usage);
      return;

    } catch (error) {
      if (error instanceof Anthropic.RateLimitError) {
        const wait = parseInt(error.headers?.['retry-after'] ?? '30', 10);
        await new Promise((r) => setTimeout(r, wait * 1000));
      } else if (error instanceof Anthropic.APIConnectionError) {
        await new Promise((r) => setTimeout(r, 2 ** attempt * 1000));
      } else {
        throw error;
      }
    } finally {
      clearTimeout(timer);
    }
  }
  throw new Error(`Failed after ${maxRetries} attempts`);
}
```

## 주요 포인트

1. **두 가지 스트리밍 레벨**: `create(stream=True)` (저수준, 메모리 효율적)와 `.stream()` (고수준, 자동 누적). 일반적으로 `.stream()` 권장.

2. **6가지 SSE 이벤트**: message_start -> content_block_start -> content_block_delta(반복) -> content_block_stop -> message_delta -> message_stop 순서로 전달. 복수 콘텐츠 블록 시 block 이벤트가 반복.

3. **Extended Thinking 스트리밍 지원**: thinking/signature 델타 이벤트가 추가되어 사고 과정을 실시간으로 수신 가능. Opus 4.6의 adaptive thinking에서 간헐적 이슈 존재.

4. **알려진 문제점**: 스트림 무한 대기(idle hang), 대용량 tool_use에서 조기 종료, 첫 토큰 지연(tool+streaming). 프로덕션에서는 외부 타임아웃과 방어적 에러 핸들링 필수.

5. **토큰 사용량**: `message_start`에서 input_tokens, `message_delta`에서 output_tokens 확인. `get_final_message()`로 캐시, 서버 도구 사용량까지 종합 확인 가능.

## 출처

- [Anthropic Python SDK GitHub](https://github.com/anthropics/anthropic-sdk-python) - v0.84.0, 소스코드 및 예제
- [Anthropic TypeScript SDK GitHub](https://github.com/anthropics/anthropic-sdk-typescript) - v0.78.0, helpers.md, 예제
- [TypeScript SDK Streaming Helpers 문서](https://github.com/anthropics/anthropic-sdk-typescript/blob/main/helpers.md)
- [Python SDK streaming 모듈 소스](https://github.com/anthropics/anthropic-sdk-python/tree/main/src/anthropic/lib/streaming)
- [Anthropic API 공식 문서](https://platform.claude.com/docs/en/api/)
- [GitHub Issue #867 - Streaming Idle Timeout 제안](https://github.com/anthropics/anthropic-sdk-typescript/issues/867)
- [GitHub Issue #842 - message_stop 없이 스트림 종료](https://github.com/anthropics/anthropic-sdk-typescript/issues/842)
- [GitHub Issue #529 - Tool + Streaming 지연](https://github.com/anthropics/anthropic-sdk-typescript/issues/529)
- [GitHub Issue #941 - content_block_delta 역직렬화 오류](https://github.com/anthropics/anthropic-sdk-python/issues/941)
- [GitHub Issue #1192 - IndexError when streaming](https://github.com/anthropics/anthropic-sdk-python/issues/1192)
- [GitHub Issue #1175 - Opus 4.6 CompactionBlock 역직렬화 버그](https://github.com/anthropics/anthropic-sdk-python/issues/1175)
- [GitHub Issue #1162 - Opus 4.6 adaptive thinking 중복 텍스트 블록](https://github.com/anthropics/anthropic-sdk-python/issues/1162)
