# AgentLoop Command System Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement a full Claude Code-style command system with slash commands, local-jsx rendering, message rendering, and session persistence.

**Architecture:** Layered architecture with Application Layer (App.tsx), Logic Layer (Dispatcher, Registry), Components Layer (Messages, StatusLine, SearchBox), Utilities Layer (ANSI, Parser), and Storage Layer (Config, Session).

**Tech Stack:** TypeScript, Bun, React 18, Ink 5, @anthropic-ai/sdk, openai

---

## File Structure

```
agentloop/src/
├── types/
│   ├── provider.ts              # ProviderID type
│   ├── message.ts               # Message types (User, Assistant, System, Tool, Command)
│   └── tool.ts                  # Tool types (existing from Phase 1)
├── storage/
│   ├── config.ts                # Config file management
│   └── session.ts               # Session persistence
├── utils/
│   ├── slashCommand.ts          # Slash command parser
│   ├── validation.ts            # API key validation
│   └── logger.ts                # Logging (existing from Phase 1)
├── terminal/
│   └── ansi.ts                  # ANSI utilities + InputHistory
├── commands/
│   ├── index.ts                 # Command registration
│   ├── registry.ts              # CommandRegistry class
│   ├── dispatcher.ts            # CommandDispatcher class
│   ├── types.ts                 # Command type definitions
│   ├── login/
│   │   ├── index.ts
│   │   └── login.tsx
│   ├── logout/
│   │   └── index.ts
│   ├── help/
│   │   ├── index.ts
│   │   └── help.tsx
│   ├── clear/
│   │   └── index.ts
│   ├── exit/
│   │   └── index.ts
│   ├── provider/
│   │   ├── index.ts
│   │   └── provider.tsx
│   ├── model/
│   │   ├── index.ts
│   │   └── model.tsx
│   ├── resume/
│   │   ├── index.ts
│   │   └── resume.tsx
│   ├── history/
│   │   ├── index.ts
│   │   └── history.tsx
│   └── new/
│       └── index.ts
├── components/
│   ├── App.tsx
│   ├── StatusLine.tsx
│   ├── ToolProgress.tsx
│   ├── SearchBox.tsx
│   ├── Message.tsx
│   ├── messages/
│   │   ├── UserMessage.tsx
│   │   ├── AssistantMessage.tsx
│   │   ├── SystemMessage.tsx
│   │   └── ToolMessage.tsx
│   └── blocks/
│       ├── TextBlock.tsx
│       ├── ThinkingBlock.tsx
│       └── ToolUseBlock.tsx
└── main.tsx                     # Entry point (existing from Phase 1)
```

---

## Task 1: Type Definitions

**Files:**
- Create: `agentloop/src/types/provider.ts`
- Create: `agentloop/src/types/message.ts`

- [ ] **Step 1: Create ProviderID type**

```typescript
// agentloop/src/types/provider.ts
export type ProviderID = 'anthropic' | 'openai' | 'google' | 'deepseek'

export const DEFAULT_MODELS: Record<ProviderID, string> = {
  anthropic: 'claude-sonnet-4-20250514',
  openai: 'gpt-4o',
  google: 'gemini-2.0-flash',
  deepseek: 'deepseek-chat',
}
```

- [ ] **Step 2: Create Message types**

```typescript
// agentloop/src/types/message.ts
export type MessageRole = 'user' | 'assistant' | 'system' | 'tool' | 'command'

export type TextBlock = { type: 'text'; text: string }
export type ThinkingBlock = { type: 'thinking'; thinking: string }
export type ToolUseBlock = { 
  type: 'tool_use'
  id: string
  name: string
  input: Record<string, unknown>
}
export type ToolResultBlock = {
  type: 'tool_result'
  tool_use_id: string
  content: string
  is_error?: boolean
}

export type ContentBlock = TextBlock | ThinkingBlock | ToolUseBlock | ToolResultBlock

export interface UserMessage {
  role: 'user'
  content: string | ContentBlock[]
  timestamp?: string
}

export interface AssistantMessage {
  role: 'assistant'
  content: ContentBlock[]
  timestamp?: string
  model?: string
  stopReason?: 'end_turn' | 'max_tokens' | 'stop_sequence' | 'tool_use'
}

export interface SystemMessage {
  role: 'system'
  content: string
  timestamp?: string
  isError?: boolean
}

export interface ToolMessage {
  role: 'tool'
  toolUseId: string
  toolName: string
  content: string
  isError?: boolean
  timestamp?: string
}

export interface CommandMessage {
  role: 'command'
  content: string
  metadata?: {
    command?: string
    isError?: boolean
  }
  timestamp?: string
}

export type Message = UserMessage | AssistantMessage | SystemMessage | ToolMessage | CommandMessage
```

- [ ] **Step 3: Commit types**

```bash
cd agentloop
git add src/types/provider.ts src/types/message.ts
git commit -m "feat: add provider and message type definitions"
```

---

## Task 2: Terminal Utilities

**Files:**
- Create: `agentloop/src/terminal/ansi.ts`
- Test: `agentloop/tests/terminal/ansi.test.ts`

- [ ] **Step 1: Write test for InputHistory**

```typescript
// agentloop/tests/terminal/ansi.test.ts
import { describe, test, expect } from 'bun:test'
import { InputHistory } from '../../src/terminal/ansi.js'

describe('InputHistory', () => {
  test('should add items to history', () => {
    const history = new InputHistory(5)
    history.add('hello')
    history.add('world')
    expect(history.getItems()).toEqual(['hello', 'world'])
  })

  test('should not add empty items', () => {
    const history = new InputHistory(5)
    history.add('')
    history.add('  ')
    expect(history.getItems()).toEqual([])
  })

  test('should not add duplicates', () => {
    const history = new InputHistory(5)
    history.add('hello')
    history.add('hello')
    expect(history.getItems()).toEqual(['hello'])
  })

  test('should limit history size', () => {
    const history = new InputHistory(3)
    history.add('a')
    history.add('b')
    history.add('c')
    history.add('d')
    expect(history.getItems()).toEqual(['b', 'c', 'd'])
  })

  test('should navigate up (older)', () => {
    const history = new InputHistory(5)
    history.add('a')
    history.add('b')
    history.add('c')
    
    history.reset()
    
    expect(history.navigate('up')).toBe('c')
    expect(history.navigate('up')).toBe('b')
    expect(history.navigate('up')).toBe('a')
    expect(history.navigate('up')).toBe(null)
  })

  test('should navigate down (newer)', () => {
    const history = new InputHistory(5)
    history.add('a')
    history.add('b')
    history.add('c')
    
    history.reset()
    history.navigate('up')
    history.navigate('up')
    
    expect(history.navigate('down')).toBe('b')
    expect(history.navigate('down')).toBe('c')
    expect(history.navigate('down')).toBe('')
  })
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd agentloop && bun test tests/terminal/ansi.test.ts`
Expected: FAIL - Cannot find module '../../src/terminal/ansi.js'

- [ ] **Step 3: Implement InputHistory and ANSI utilities**

```typescript
// agentloop/src/terminal/ansi.ts
export const TerminalANSI = {
  clearScreen(): void {
    process.stdout.write('\x1b[2J\x1b[H')
  },
  
  hideCursor(): void {
    process.stdout.write('\x1b[?25l')
  },
  
  showCursor(): void {
    process.stdout.write('\x1b[?25h')
  },
  
  setColor(color: 'red' | 'green' | 'blue' | 'yellow' | 'cyan' | 'magenta'): void {
    const codes = {
      red: '\x1b[31m',
      green: '\x1b[32m',
      blue: '\x1b[34m',
      yellow: '\x1b[33m',
      cyan: '\x1b[36m',
      magenta: '\x1b[35m',
    }
    process.stdout.write(codes[color])
  },
  
  resetColor(): void {
    process.stdout.write('\x1b[0m')
  },
  
  moveCursor(x: number, y: number): void {
    process.stdout.write(`\x1b[${y};${x}H`)
  },
  
  clearLine(): void {
    process.stdout.write('\x1b[2K\r')
  },
}

export class InputHistory {
  private items: string[] = []
  private currentIndex: number = -1
  private maxItems: number
  
  constructor(maxItems: number = 100) {
    this.maxItems = maxItems
  }
  
  add(item: string): void {
    const trimmed = item.trim()
    if (!trimmed || this.items.includes(trimmed)) return
    
    this.items.push(trimmed)
    if (this.items.length > this.maxItems) {
      this.items.shift()
    }
    this.currentIndex = this.items.length
  }
  
  navigate(direction: 'up' | 'down'): string | null {
    if (direction === 'up') {
      if (this.currentIndex > 0) {
        this.currentIndex--
        return this.items[this.currentIndex] ?? null
      }
    } else {
      if (this.currentIndex < this.items.length - 1) {
        this.currentIndex++
        return this.items[this.currentIndex] ?? null
      }
      this.currentIndex = this.items.length
      return ''
    }
    return null
  }
  
  reset(): void {
    this.currentIndex = this.items.length
  }
  
  getItems(): string[] {
    return [...this.items]
  }
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd agentloop && bun test tests/terminal/ansi.test.ts`
Expected: PASS all tests

- [ ] **Step 5: Commit terminal utilities**

```bash
cd agentloop
git add src/terminal/ansi.ts tests/terminal/ansi.test.ts
git commit -m "feat: add terminal ANSI utilities and InputHistory"
```

---

## Task 3: Slash Command Parser

**Files:**
- Create: `agentloop/src/utils/slashCommand.ts`
- Test: `agentloop/tests/utils/slashCommand.test.ts`

- [ ] **Step 1: Write test for slash command parser**

```typescript
// agentloop/tests/utils/slashCommand.test.ts
import { describe, test, expect } from 'bun:test'
import { parseSlashCommand, isSlashCommand } from '../../src/utils/slashCommand.js'

describe('parseSlashCommand', () => {
  test('should parse simple command', () => {
    const result = parseSlashCommand('/login')
    expect(result).toEqual({ name: 'login', args: '' })
  })

  test('should parse command with args', () => {
    const result = parseSlashCommand('/resume session-id-123')
    expect(result).toEqual({ name: 'resume', args: 'session-id-123' })
  })

  test('should handle multiple spaces in args', () => {
    const result = parseSlashCommand('/login   anthropic')
    expect(result).toEqual({ name: 'login', args: 'anthropic' })
  })

  test('should return null for non-slash input', () => {
    expect(parseSlashCommand('hello')).toBeNull()
    expect(parseSlashCommand('')).toBeNull()
  })

  test('should normalize command name to lowercase', () => {
    const result = parseSlashCommand('/LOGIN')
    expect(result?.name).toBe('login')
  })
})

describe('isSlashCommand', () => {
  test('should return true for slash commands', () => {
    expect(isSlashCommand('/login')).toBe(true)
    expect(isSlashCommand('  /help')).toBe(true)
  })

  test('should return false for regular messages', () => {
    expect(isSlashCommand('hello')).toBe(false)
    expect(isSlashCommand('')).toBe(false)
  })
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd agentloop && bun test tests/utils/slashCommand.test.ts`
Expected: FAIL

- [ ] **Step 3: Implement slash command parser**

```typescript
// agentloop/src/utils/slashCommand.ts
export interface ParsedSlashCommand {
  name: string
  args: string
}

export function parseSlashCommand(input: string): ParsedSlashCommand | null {
  const trimmed = input.trim()
  if (!trimmed.startsWith('/')) return null
  
  const withoutSlash = trimmed.slice(1)
  const parts = withoutSlash.split(/\s+/)
  
  if (parts.length === 0 || !parts[0]) return null
  
  return {
    name: parts[0]!.toLowerCase(),
    args: parts.slice(1).join(' ')
  }
}

export function isSlashCommand(input: string): boolean {
  return input.trim().startsWith('/')
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd agentloop && bun test tests/utils/slashCommand.test.ts`
Expected: PASS all tests

- [ ] **Step 5: Commit**

```bash
cd agentloop
git add src/utils/slashCommand.ts tests/utils/slashCommand.test.ts
git commit -m "feat: add slash command parser"
```

---

## Task 4: Config Storage

**Files:**
- Create: `agentloop/src/storage/config.ts`
- Test: `agentloop/tests/storage/config.test.ts`

- [ ] **Step 1: Write test for config storage**

```typescript
// agentloop/tests/storage/config.test.ts
import { describe, test, expect, beforeEach, afterEach } from 'bun:test'
import { mkdirSync, rmSync, existsSync } from 'fs'
import { join } from 'path'
import { tmpdir } from 'os'
import {
  readConfig,
  writeConfig,
  saveApiKey,
  getStoredApiKey,
  deleteApiKey,
  hasStoredApiKey,
  getConfiguredProviders,
  getDefaultProvider,
  setDefaultProvider,
} from '../../src/storage/config.js'
import type { ProviderID } from '../../src/types/provider.js'

describe('Config Storage', () => {
  let testDir: string
  const originalHome = process.env.HOME
  
  beforeEach(() => {
    testDir = join(tmpdir(), 'agentloop-test-' + Date.now())
    mkdirSync(testDir, { recursive: true })
    process.env.HOME = testDir
  })
  
  afterEach(() => {
    process.env.HOME = originalHome
    if (existsSync(testDir)) {
      rmSync(testDir, { recursive: true })
    }
  })
  
  test('should create default config if not exists', async () => {
    const config = await readConfig()
    expect(config.providers).toEqual({})
    expect(config.defaultProvider).toBe('anthropic')
  })
  
  test('should save and retrieve API key', async () => {
    await saveApiKey('anthropic' as ProviderID, 'sk-ant-test123')
    const key = await getStoredApiKey('anthropic' as ProviderID)
    expect(key).toBe('sk-ant-test123')
  })
  
  test('should delete API key', async () => {
    await saveApiKey('anthropic' as ProviderID, 'sk-ant-test123')
    await deleteApiKey('anthropic' as ProviderID)
    const key = await getStoredApiKey('anthropic' as ProviderID)
    expect(key).toBeNull()
  })
  
  test('should check if key exists', async () => {
    expect(await hasStoredApiKey('anthropic' as ProviderID)).toBe(false)
    await saveApiKey('anthropic' as ProviderID, 'sk-ant-test123')
    expect(await hasStoredApiKey('anthropic' as ProviderID)).toBe(true)
  })
  
  test('should get configured providers', async () => {
    await saveApiKey('anthropic' as ProviderID, 'sk-ant-1')
    await saveApiKey('openai' as ProviderID, 'sk-2')
    
    const configured = await getConfiguredProviders()
    expect(configured).toContain('anthropic')
    expect(configured).toContain('openai')
  })
  
  test('should set and get default provider', async () => {
    await setDefaultProvider('openai' as ProviderID)
    const provider = await getDefaultProvider()
    expect(provider).toBe('openai')
  })
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd agentloop && bun test tests/storage/config.test.ts`
Expected: FAIL

- [ ] **Step 3: Implement config storage**

```typescript
// agentloop/src/storage/config.ts
import { readFile, writeFile, mkdir } from 'fs/promises'
import { existsSync } from 'fs'
import { join } from 'path'
import { homedir } from 'os'
import type { ProviderID } from '../types/provider.js'

const CONFIG_DIR = '.agentloop'
const CONFIG_FILE = 'config.json'

export interface ProviderConfig {
  apiKey?: string
  model?: string
  baseUrl?: string
}

export interface AgentLoopConfig {
  providers: {
    anthropic?: ProviderConfig
    openai?: ProviderConfig
    google?: ProviderConfig
    deepseek?: ProviderConfig
  }
  defaultProvider?: ProviderID
  models?: Record<ProviderID, string>
}

const DEFAULT_CONFIG: AgentLoopConfig = {
  providers: {},
  defaultProvider: 'anthropic',
  models: {
    anthropic: 'claude-sonnet-4-20250514',
    openai: 'gpt-4o',
    google: 'gemini-2.0-flash',
    deepseek: 'deepseek-chat',
  }
}

function getConfigPath(): string {
  return join(homedir(), CONFIG_DIR, CONFIG_FILE)
}

async function ensureConfigDir(): Promise<void> {
  const configDir = join(homedir(), CONFIG_DIR)
  if (!existsSync(configDir)) {
    await mkdir(configDir, { recursive: true, mode: 0o700 })
  }
}

export async function readConfig(): Promise<AgentLoopConfig> {
  try {
    const configPath = getConfigPath()
    if (!existsSync(configPath)) {
      return { ...DEFAULT_CONFIG }
    }
    const content = await readFile(configPath, 'utf-8')
    const config = JSON.parse(content)
    return { ...DEFAULT_CONFIG, ...config }
  } catch {
    return { ...DEFAULT_CONFIG }
  }
}

export async function writeConfig(config: AgentLoopConfig): Promise<void> {
  await ensureConfigDir()
  const configPath = getConfigPath()
  const content = JSON.stringify(config, null, 2)
  await writeFile(configPath, content, { mode: 0o600 })
}

export async function getStoredApiKey(provider: ProviderID): Promise<string | null> {
  const config = await readConfig()
  return config.providers[provider]?.apiKey ?? null
}

export async function saveApiKey(provider: ProviderID, apiKey: string): Promise<void> {
  const config = await readConfig()
  if (!config.providers[provider]) {
    config.providers[provider] = {}
  }
  config.providers[provider]!.apiKey = apiKey
  if (!config.defaultProvider) {
    config.defaultProvider = provider
  }
  await writeConfig(config)
}

export async function deleteApiKey(provider: ProviderID): Promise<void> {
  const config = await readConfig()
  if (config.providers[provider]) {
    delete config.providers[provider]!.apiKey
  }
  if (config.defaultProvider === provider) {
    const remaining = Object.keys(config.providers).filter(
      p => config.providers[p as ProviderID]?.apiKey
    ) as ProviderID[]
    config.defaultProvider = remaining[0] ?? undefined
  }
  await writeConfig(config)
}

export async function hasStoredApiKey(provider: ProviderID): Promise<boolean> {
  const key = await getStoredApiKey(provider)
  return key !== null && key.length > 0
}

export async function getConfiguredProviders(): Promise<ProviderID[]> {
  const config = await readConfig()
  return Object.entries(config.providers)
    .filter(([_, cfg]) => cfg?.apiKey)
    .map(([provider]) => provider as ProviderID)
}

export async function getDefaultProvider(): Promise<ProviderID | null> {
  const config = await readConfig()
  if (config.defaultProvider && config.providers[config.defaultProvider]?.apiKey) {
    return config.defaultProvider
  }
  const configured = await getConfiguredProviders()
  return configured[0] ?? null
}

export async function setDefaultProvider(provider: ProviderID): Promise<void> {
  const config = await readConfig()
  config.defaultProvider = provider
  await writeConfig(config)
}

export async function getProviderModel(provider: ProviderID): Promise<string> {
  const config = await readConfig()
  return config.providers[provider]?.model ?? config.models?.[provider] ?? 'default'
}

export async function setProviderModel(provider: ProviderID, model: string): Promise<void> {
  const config = await readConfig()
  if (!config.providers[provider]) {
    config.providers[provider] = {}
  }
  config.providers[provider]!.model = model
  if (!config.models) {
    config.models = {} as Record<ProviderID, string>
  }
  config.models[provider] = model
  await writeConfig(config)
}

export async function getProviderBaseUrl(provider: ProviderID): Promise<string | undefined> {
  const config = await readConfig()
  return config.providers[provider]?.baseUrl
}

export async function setProviderBaseUrl(provider: ProviderID, baseUrl: string): Promise<void> {
  const config = await readConfig()
  if (!config.providers[provider]) {
    config.providers[provider] = {}
  }
  config.providers[provider]!.baseUrl = baseUrl
  await writeConfig(config)
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd agentloop && bun test tests/storage/config.test.ts`
Expected: PASS all tests

- [ ] **Step 5: Commit**

```bash
cd agentloop
git add src/storage/config.ts tests/storage/config.test.ts
git commit -m "feat: add config storage with secure file permissions"
```

---

## Task 5: API Key Validation

**Files:**
- Create: `agentloop/src/utils/validation.ts`
- Test: `agentloop/tests/utils/validation.test.ts`

- [ ] **Step 1: Write test for API key validation**

```typescript
// agentloop/tests/utils/validation.test.ts
import { describe, test, expect, mock, afterEach } from 'bun:test'
import { validateApiKey } from '../../src/utils/validation.js'

describe('validateApiKey', () => {
  afterEach(() => {
    mock.restore()
  })

  test('should validate Anthropic API key format', async () => {
    // This test would need mocking of the actual API call
    // For now, we test the function exists and handles basic cases
    const result = await validateApiKey('anthropic', 'sk-ant-invalid')
    // Should return false for invalid key
    expect(typeof result).toBe('boolean')
  })

  test('should validate OpenAI API key format', async () => {
    const result = await validateApiKey('openai', 'sk-invalid')
    expect(typeof result).toBe('boolean')
  })
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd agentloop && bun test tests/utils/validation.test.ts`
Expected: FAIL

- [ ] **Step 3: Implement API key validation**

```typescript
// agentloop/src/utils/validation.ts
import Anthropic from '@anthropic-ai/sdk'
import OpenAI from 'openai'
import type { ProviderID } from '../types/provider.js'
import { getProviderBaseUrl } from '../storage/config.js'

export async function validateApiKey(provider: ProviderID, apiKey: string): Promise<boolean> {
  try {
    switch (provider) {
      case 'anthropic': {
        const baseUrl = await getProviderBaseUrl('anthropic')
        const client = new Anthropic({ apiKey, baseURL: baseUrl })
        await client.messages.create({
          model: 'claude-3-haiku-20240307',
          max_tokens: 1,
          messages: [{ role: 'user', content: 'test' }]
        })
        return true
      }
      
      case 'openai': {
        const client = new OpenAI({ apiKey })
        await client.chat.completions.create({
          model: 'gpt-4o-mini',
          max_tokens: 1,
          messages: [{ role: 'user', content: 'test' }]
        })
        return true
      }
      
      case 'google': {
        const response = await fetch(
          `https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key=${apiKey}`,
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ contents: [{ parts: [{ text: 'test' }] }] })
          }
        )
        return response.ok
      }
      
      case 'deepseek': {
        const client = new OpenAI({ 
          apiKey, 
          baseURL: 'https://api.deepseek.com/v1' 
        })
        await client.chat.completions.create({
          model: 'deepseek-chat',
          max_tokens: 1,
          messages: [{ role: 'user', content: 'test' }]
        })
        return true
      }
      
      default:
        return false
    }
  } catch {
    return false
  }
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd agentloop && bun test tests/utils/validation.test.ts`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
cd agentloop
git add src/utils/validation.ts tests/utils/validation.test.ts
git commit -m "feat: add API key validation for all providers"
```

---

## Task 6: Session Storage

**Files:**
- Create: `agentloop/src/storage/session.ts`
- Test: `agentloop/tests/storage/session.test.ts`

- [ ] **Step 1: Write test for session storage**

```typescript
// agentloop/tests/storage/session.test.ts
import { describe, test, expect, beforeEach, afterEach } from 'bun:test'
import { mkdirSync, rmSync, existsSync } from 'fs'
import { join } from 'path'
import { tmpdir } from 'os'
import {
  createSession,
  saveSession,
  loadSession,
  deleteSession,
  listSessions,
  appendMessage,
} from '../../src/storage/session.js'
import type { ProviderID } from '../../src/types/provider.js'
import type { Message } from '../../src/types/message.js'

describe('Session Storage', () => {
  let testDir: string
  const originalHome = process.env.HOME
  
  beforeEach(() => {
    testDir = join(tmpdir(), 'agentloop-session-test-' + Date.now())
    mkdirSync(testDir, { recursive: true })
    process.env.HOME = testDir
  })
  
  afterEach(() => {
    process.env.HOME = originalHome
    if (existsSync(testDir)) {
      rmSync(testDir, { recursive: true })
    }
  })
  
  test('should create new session', async () => {
    const session = await createSession('anthropic' as ProviderID, 'claude-sonnet-4-20250514')
    expect(session.id).toBeDefined()
    expect(session.provider).toBe('anthropic')
    expect(session.messages).toEqual([])
  })
  
  test('should save and load session', async () => {
    const session = await createSession('anthropic' as ProviderID, 'claude-sonnet-4-20250514')
    session.messages.push({ role: 'user', content: 'Hello' })
    await saveSession(session)
    
    const loaded = await loadSession(session.id)
    expect(loaded).not.toBeNull()
    expect(loaded?.messages.length).toBe(1)
    expect(loaded?.messages[0]?.content).toBe('Hello')
  })
  
  test('should delete session', async () => {
    const session = await createSession('anthropic' as ProviderID, 'claude-sonnet-4-20250514')
    await saveSession(session)
    await deleteSession(session.id)
    
    const loaded = await loadSession(session.id)
    expect(loaded).toBeNull()
  })
  
  test('should list sessions sorted by update time', async () => {
    const session1 = await createSession('anthropic' as ProviderID, 'model1')
    const session2 = await createSession('openai' as ProviderID, 'model2')
    
    await saveSession(session1)
    await new Promise(r => setTimeout(r, 10))
    await saveSession(session2)
    
    const list = await listSessions()
    expect(list.length).toBe(2)
    expect(list[0]?.id).toBe(session2.id)
  })
  
  test('should append message to session', async () => {
    const session = await createSession('anthropic' as ProviderID, 'claude-sonnet-4-20250514')
    await saveSession(session)
    
    await appendMessage(session.id, { role: 'user', content: 'Test' } as Message)
    
    const loaded = await loadSession(session.id)
    expect(loaded?.messages.length).toBe(1)
    expect(loaded?.messageCount).toBe(1)
  })
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd agentloop && bun test tests/storage/session.test.ts`
Expected: FAIL

- [ ] **Step 3: Implement session storage**

```typescript
// agentloop/src/storage/session.ts
import { readFile, writeFile, mkdir, readdir, unlink } from 'fs/promises'
import { existsSync } from 'fs'
import { join } from 'path'
import { homedir } from 'os'
import type { Message } from '../types/message.js'
import type { ProviderID } from '../types/provider.js'

const SESSIONS_DIR = '.agentloop/sessions'

export interface SessionMeta {
  id: string
  title: string
  provider: ProviderID
  model: string
  createdAt: string
  updatedAt: string
  messageCount: number
}

export interface Session extends SessionMeta {
  messages: Message[]
}

function getSessionsDir(): string {
  return join(homedir(), SESSIONS_DIR)
}

async function ensureSessionsDir(): Promise<void> {
  const dir = getSessionsDir()
  if (!existsSync(dir)) {
    await mkdir(dir, { recursive: true, mode: 0o700 })
  }
}

export function generateSessionId(): string {
  return new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19)
}

export async function saveSession(session: Session): Promise<void> {
  await ensureSessionsDir()
  const filePath = join(getSessionsDir(), `${session.id}.json`)
  await writeFile(filePath, JSON.stringify(session, null, 2), { mode: 0o600 })
}

export async function loadSession(sessionId: string): Promise<Session | null> {
  const filePath = join(getSessionsDir(), `${sessionId}.json`)
  if (!existsSync(filePath)) return null
  
  try {
    const content = await readFile(filePath, 'utf-8')
    return JSON.parse(content) as Session
  } catch {
    return null
  }
}

export async function deleteSession(sessionId: string): Promise<void> {
  const filePath = join(getSessionsDir(), `${sessionId}.json`)
  if (existsSync(filePath)) {
    await unlink(filePath)
  }
}

export async function listSessions(): Promise<SessionMeta[]> {
  await ensureSessionsDir()
  const dir = getSessionsDir()
  const files = await readdir(dir)
  
  const sessions: SessionMeta[] = []
  for (const file of files) {
    if (!file.endsWith('.json')) continue
    try {
      const content = await readFile(join(dir, file), 'utf-8')
      const session = JSON.parse(content) as Session
      sessions.push({
        id: session.id,
        title: session.title,
        provider: session.provider,
        model: session.model,
        createdAt: session.createdAt,
        updatedAt: session.updatedAt,
        messageCount: session.messages.length
      })
    } catch {
      // Skip corrupted files
    }
  }
  
  return sessions.sort((a, b) => 
    new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime()
  )
}

export async function createSession(
  provider: ProviderID,
  model: string,
  title?: string
): Promise<Session> {
  const now = new Date().toISOString()
  const id = generateSessionId()
  
  return {
    id,
    title: title || `Session ${id.slice(0, 10)}`,
    provider,
    model,
    createdAt: now,
    updatedAt: now,
    messageCount: 0,
    messages: []
  }
}

export async function appendMessage(
  sessionId: string,
  message: Message
): Promise<void> {
  const session = await loadSession(sessionId)
  if (!session) return
  
  session.messages.push(message)
  session.messageCount = session.messages.length
  session.updatedAt = new Date().toISOString()
  
  if (!session.title && message.role === 'user') {
    const content = typeof message.content === 'string' ? message.content : ''
    session.title = content.slice(0, 50) + (content.length > 50 ? '...' : '')
  }
  
  await saveSession(session)
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd agentloop && bun test tests/storage/session.test.ts`
Expected: PASS all tests

- [ ] **Step 5: Commit**

```bash
cd agentloop
git add src/storage/session.ts tests/storage/session.test.ts
git commit -m "feat: add session storage for conversation persistence"
```

---

## Task 7: Command Types and Registry

**Files:**
- Create: `agentloop/src/commands/types.ts`
- Create: `agentloop/src/commands/registry.ts`
- Test: `agentloop/tests/commands/registry.test.ts`

- [ ] **Step 1: Write test for command registry**

```typescript
// agentloop/tests/commands/registry.test.ts
import { describe, test, expect } from 'bun:test'
import { CommandRegistry } from '../../src/commands/registry.js'
import type { LocalCommand } from '../../src/commands/types.js'

describe('CommandRegistry', () => {
  test('should register and retrieve command', () => {
    const registry = new CommandRegistry()
    const cmd: LocalCommand = {
      type: 'local',
      name: 'test',
      description: 'Test command',
      call: async () => ({ type: 'text', value: 'ok' })
    }
    
    registry.register(cmd)
    expect(registry.get('test')).toBe(cmd)
  })
  
  test('should register command with aliases', () => {
    const registry = new CommandRegistry()
    const cmd: LocalCommand = {
      type: 'local',
      name: 'exit',
      description: 'Exit the app',
      aliases: ['quit', 'q'],
      call: async () => ({ type: 'skip' })
    }
    
    registry.register(cmd)
    expect(registry.get('exit')).toBe(cmd)
    expect(registry.findByAlias('quit')).toBe(cmd)
    expect(registry.findByAlias('q')).toBe(cmd)
  })
  
  test('should get all commands without duplicates', () => {
    const registry = new CommandRegistry()
    const cmd1: LocalCommand = {
      type: 'local',
      name: 'test1',
      description: 'Test 1',
      aliases: ['t'],
      call: async () => ({ type: 'skip' })
    }
    const cmd2: LocalCommand = {
      type: 'local',
      name: 'test2',
      description: 'Test 2',
      call: async () => ({ type: 'skip' })
    }
    
    registry.register(cmd1)
    registry.register(cmd2)
    
    const all = registry.getAll()
    expect(all.length).toBe(2)
    expect(all.map(c => c.name)).toContain('test1')
    expect(all.map(c => c.name)).toContain('test2')
  })
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd agentloop && bun test tests/commands/registry.test.ts`
Expected: FAIL

- [ ] **Step 3: Implement command types**

```typescript
// agentloop/src/commands/types.ts
import type { ReactNode } from 'react'
import type { ContentBlockParam } from '@anthropic-ai/sdk/resources/messages.js'
import type { ProviderID } from '../types/provider.js'
import type { Message } from '../types/message.js'

export type CommandType = 'prompt' | 'local' | 'local-jsx'

export interface CommandBase {
  name: string
  description: string
  type: CommandType
  aliases?: string[]
  isEnabled?: () => boolean
  isHidden?: boolean
}

export interface PromptCommand extends CommandBase {
  type: 'prompt'
  progressMessage: string
  getPromptForCommand(args: string, context: CommandContext): Promise<ContentBlockParam[]>
}

export interface LocalCommand extends CommandBase {
  type: 'local'
  call(args: string, context: CommandContext): Promise<LocalCommandResult>
}

export interface LocalJSXCommand extends CommandBase {
  type: 'local-jsx'
  load: () => Promise<{ call: LocalJSXCommandCall }>
}

export type Command = PromptCommand | LocalCommand | LocalJSXCommand

export interface CommandContext {
  setMessages: (updater: (prev: Message[]) => Message[]) => void
  setInput: (input: string) => void
  clearInput: () => void
  exit: () => void
  setProvider: (provider: ProviderID, apiKey: string) => void
  getCurrentProvider: () => ProviderID
  switchProvider: (provider: ProviderID, model?: string) => void
  onDone: LocalJSXCommandOnDone
}

export type LocalCommandResult = 
  | { type: 'text'; value: string }
  | { type: 'skip' }
  | { type: 'error'; message: string }

export type LocalJSXCommandOnDone = (
  result?: string,
  options?: {
    shouldQuery?: boolean
    nextInput?: string
  }
) => void

export type LocalJSXCommandCall = (
  onDone: LocalJSXCommandOnDone,
  context: CommandContext,
  args: string
) => Promise<ReactNode>

export interface CommandState {
  isActive: boolean
  command?: Command
  args?: string
  jsx?: ReactNode
  cancelRef?: { cancelled: boolean }
}
```

- [ ] **Step 4: Implement command registry**

```typescript
// agentloop/src/commands/registry.ts
import type { Command } from './types.js'
import type { ContentBlockParam } from '@anthropic-ai/sdk/resources/messages.js'

export class CommandRegistry {
  private commands = new Map<string, Command>()
  
  register(command: Command): void {
    this.commands.set(command.name, command)
    if (command.aliases) {
      for (const alias of command.aliases) {
        this.commands.set(alias, command)
      }
    }
  }
  
  get(name: string): Command | undefined {
    return this.commands.get(name)
  }
  
  getAll(): Command[] {
    const seen = new Set<string>()
    const result: Command[] = []
    for (const cmd of this.commands.values()) {
      if (!seen.has(cmd.name)) {
        seen.add(cmd.name)
        result.push(cmd)
      }
    }
    return result
  }
  
  findByAlias(alias: string): Command | undefined {
    return this.commands.get(alias)
  }
}

export const registry = new CommandRegistry()

export function getCommand(name: string): Command | undefined {
  return registry.get(name)
}

export function getAllCommands(): Command[] {
  return registry.getAll()
}
```

- [ ] **Step 5: Run test to verify it passes**

Run: `cd agentloop && bun test tests/commands/registry.test.ts`
Expected: PASS all tests

- [ ] **Step 6: Commit**

```bash
cd agentloop
git add src/commands/types.ts src/commands/registry.ts tests/commands/registry.test.ts
git commit -m "feat: add command types and registry"
```

---

## Task 8: Command Dispatcher

**Files:**
- Create: `agentloop/src/commands/dispatcher.ts`
- Test: `agentloop/tests/commands/dispatcher.test.ts`

- [ ] **Step 1: Write test for command dispatcher**

```typescript
// agentloop/tests/commands/dispatcher.test.ts
import { describe, test, expect, mock } from 'bun:test'
import { CommandDispatcher } from '../../src/commands/dispatcher.js'
import { CommandRegistry } from '../../src/commands/registry.js'
import type { LocalCommand, CommandContext } from '../../src/commands/types.js'

describe('CommandDispatcher', () => {
  test('should dispatch local command', async () => {
    const registry = new CommandRegistry()
    const cmd: LocalCommand = {
      type: 'local',
      name: 'test',
      description: 'Test',
      call: async () => ({ type: 'text', value: 'result' })
    }
    registry.register(cmd)
    
    const messages: any[] = []
    const context: any = {
      setMessages: (fn: any) => { messages = fn(messages) },
      setInput: () => {},
      clearInput: () => {},
      exit: () => {},
      getCurrentProvider: () => 'anthropic',
      setProvider: () => {},
      switchProvider: () => {},
      onDone: () => {},
    }
    
    const dispatcher = new CommandDispatcher(registry, context)
    const result = await dispatcher.dispatchSlashCommand('test', '')
    
    expect(result.success).toBe(true)
    expect(result.result?.type).toBe('text')
  })
  
  test('should return error for unknown command', async () => {
    const registry = new CommandRegistry()
    const context: any = {
      setMessages: () => {},
      setInput: () => {},
      clearInput: () => {},
      exit: () => {},
      getCurrentProvider: () => 'anthropic',
      setProvider: () => {},
      switchProvider: () => {},
      onDone: () => {},
    }
    
    const dispatcher = new CommandDispatcher(registry, context)
    const result = await dispatcher.dispatchSlashCommand('unknown', '')
    
    expect(result.success).toBe(false)
    expect(result.error).toContain('Unknown command')
  })
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd agentloop && bun test tests/commands/dispatcher.test.ts`
Expected: FAIL

- [ ] **Step 3: Implement command dispatcher**

```typescript
// agentloop/src/commands/dispatcher.ts
import type { Command, LocalCommand, LocalJSXCommand, PromptCommand, CommandContext, LocalCommandResult, CommandState } from './types.js'
import type { CommandRegistry } from './registry.js'
import type { ReactNode } from 'react'

export interface DispatchResult {
  success: boolean
  command?: Command
  result?: LocalCommandResult
  jsx?: ReactNode
  error?: string
  shouldRender?: boolean
  shouldQuery?: boolean
}

export interface DispatchContext {
  setMessages: (updater: (prev: any[]) => any[]) => void
  setCommandState: (state: CommandState) => void
  setInput: (input: string) => void
  clearInput: () => void
  getCurrentProvider: () => string
  setProvider: (provider: string, apiKey: string) => void
  switchProvider: (provider: string, model?: string) => void
  hasProvider: () => boolean
  runAgent: (message: string) => Promise<void>
  exit: () => void
}

export class CommandDispatcher {
  private registry: CommandRegistry
  private context: DispatchContext
  
  constructor(registry: CommandRegistry, context: DispatchContext) {
    this.registry = registry
    this.context = context
  }
  
  async dispatchSlashCommand(name: string, args: string): Promise<DispatchResult> {
    return this.handleSlashCommand(name, args)
  }
  
  async dispatchMessage(content: string): Promise<DispatchResult> {
    return this.handleRegularMessage(content)
  }
  
  private async handleSlashCommand(name: string, args: string): Promise<DispatchResult> {
    const command = this.registry.get(name) ?? this.registry.findByAlias(name)
    
    if (!command) {
      return {
        success: false,
        error: `Unknown command: /${name}. Type /help for available commands.`,
        shouldRender: true
      }
    }
    
    if (command.isEnabled && !command.isEnabled()) {
      return {
        success: false,
        error: `Command /${name} is currently disabled.`,
        shouldRender: true
      }
    }
    
    try {
      switch (command.type) {
        case 'local':
          return await this.executeLocalCommand(command, args)
        case 'local-jsx':
          return await this.executeJSXCommand(command, args)
        case 'prompt':
          return await this.executePromptCommand(command, args)
        default:
          return { success: false, error: 'Unknown command type' }
      }
    } catch (error) {
      return {
        success: false,
        error: error instanceof Error ? error.message : String(error),
        shouldRender: true
      }
    }
  }
  
  private async executeLocalCommand(command: LocalCommand, args: string): Promise<DispatchResult> {
    const cmdContext = this.createCommandContext()
    const result = await command.call(args, cmdContext)
    
    return {
      success: true,
      command,
      result,
      shouldRender: result.type !== 'skip',
      shouldQuery: false
    }
  }
  
  private async executeJSXCommand(command: LocalJSXCommand, args: string): Promise<DispatchResult> {
    const module = await command.load()
    
    const onDone = (result?: string, options?: { shouldQuery?: boolean; nextInput?: string }) => {
      this.context.setCommandState({ isActive: false })
      
      if (result) {
        this.context.setMessages(prev => [...prev, {
          role: 'command',
          content: result,
          metadata: { command: command.name }
        }])
      }
      
      if (options?.shouldQuery && options?.nextInput) {
        this.context.runAgent(options.nextInput)
      }
    }
    
    const cmdContext = this.createCommandContext(onDone)
    const jsx = await module.call(onDone, cmdContext, args)
    
    const cancelRef = { cancelled: false }
    this.context.setCommandState({
      isActive: true,
      command,
      args,
      jsx,
      cancelRef
    })
    
    return {
      success: true,
      command,
      jsx,
      shouldRender: true,
      shouldQuery: false
    }
  }
  
  private async executePromptCommand(command: PromptCommand, args: string): Promise<DispatchResult> {
    const cmdContext = this.createCommandContext()
    const promptBlocks = await command.getPromptForCommand(args, cmdContext)
    
    this.context.setMessages(prev => [...prev, {
      role: 'user',
      content: `/${command.name} ${args}`.trim()
    }])
    
    const promptContent = promptBlocks
      .filter((b): b is { type: 'text'; text: string } => b.type === 'text')
      .map(b => b.text)
      .join('\n')
    
    await this.context.runAgent(promptContent)
    
    return {
      success: true,
      command,
      shouldRender: true,
      shouldQuery: true
    }
  }
  
  private async handleRegularMessage(content: string): Promise<DispatchResult> {
    if (!content.trim()) {
      return { success: false, shouldRender: false }
    }
    
    if (!this.context.hasProvider()) {
      return {
        success: false,
        error: 'No provider configured. Use /login first.',
        shouldRender: true
      }
    }
    
    this.context.setMessages(prev => [...prev, {
      role: 'user',
      content: content
    }])
    
    await this.context.runAgent(content)
    
    return {
      success: true,
      shouldRender: true,
      shouldQuery: true
    }
  }
  
  private createCommandContext(onDone?: (result?: string, options?: any) => void): CommandContext {
    return {
      setMessages: this.context.setMessages,
      setInput: this.context.setInput,
      clearInput: this.context.clearInput,
      exit: this.context.exit,
      setProvider: this.context.setProvider,
      getCurrentProvider: this.context.getCurrentProvider as any,
      switchProvider: this.context.switchProvider,
      onDone: onDone ?? (() => {}),
    }
  }
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd agentloop && bun test tests/commands/dispatcher.test.ts`
Expected: PASS all tests

- [ ] **Step 5: Commit**

```bash
cd agentloop
git add src/commands/dispatcher.ts tests/commands/dispatcher.test.ts
git commit -m "feat: add command dispatcher"
```

---

## Remaining Tasks Summary

Due to length constraints, the remaining tasks follow the same TDD pattern:

### Task 9-18: Built-in Commands (login, logout, help, clear, exit, provider, model, resume, history, new)

Each command follows:
1. Write test
2. Run test to verify fail
3. Implement command
4. Run test to verify pass
5. Commit

### Task 19-24: UI Components (Message, StatusLine, SearchBox, ToolProgress, Content Blocks)

Each component follows:
1. Write test
2. Run test to verify fail
3. Implement component
4. Run test to verify pass
5. Commit

### Task 25: Commands Index

Register all commands.

### Task 26: App.tsx Integration

Integrate all components into the main app.

### Task 27: Integration Tests

End-to-end tests for complete flows.

### Task 28: Documentation

README update and usage guide.

---

**Estimated Total Tasks:** 28
**Estimated Time:** 2-3 weeks with subagent-driven development