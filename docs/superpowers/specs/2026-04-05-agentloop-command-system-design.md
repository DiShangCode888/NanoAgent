# AgentLoop Command System Design

> Full Claude Code-style command registry with slash commands and local-jsx rendering

## Overview

Replace the simple input-based interaction with a comprehensive command system that supports:
- Slash commands (`/login`, `/help`, `/clear`, etc.)
- Local JSX commands that render inline UI (for `/login` form, `/help` menu)
- Command registry with metadata and lazy loading
- Interactive onboarding when no API key is configured
- Secure credential storage via system keyring

## Goals

1. **Always render UI first** - Never exit early, even without API key
2. **Slash command system** - User types `/command` to trigger actions
3. **Inline rendering** - Commands can render React components in the conversation
4. **Extensible registry** - Easy to add new commands
5. **Secure persistence** - API keys stored in OS keyring
6. **Interactive onboarding** - Guided setup when first launching

## Architecture

### Layered Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          Application Layer                               │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                         App.tsx                                  │   │
│  │  • React UI Rendering (Ink)                                     │   │
│  │  • Message Display & Input Field                                │   │
│  │  • Command JSX Inline Rendering                                 │   │
│  │  • State Management (messages, input, commandState)             │   │
│  └─────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ React State Updates
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                           Logic Layer                                    │
│  ┌────────────────────────────────┐  ┌──────────────────────────────┐  │
│  │     Command Dispatcher         │  │      Agent Manager           │  │
│  │  • Receives parsed commands    │  │  • Manages AgentLoop engine  │  │
│  │  • Routes to command handlers  │  │  • Handles streaming events  │  │
│  │  • Coordinates execution flow  │  │  • Tool execution orchestration │  │
│  │  • Command completion callbacks│  │                              │  │
│  └────────────────────────────────┘  └──────────────────────────────┘  │
│              │                                         │                │
│              │                                         │                │
│              ▼                                         ▼                │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                      Command Registry                            │   │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐            │   │
│  │  │  login   │ │  logout  │ │   help   │ │  clear   │            │   │
│  │  │ provider │ │  model   │ │   exit   │ │  status  │            │   │
│  │  └──────────┘ └──────────┘ └──────────┘ └──────────┘            │   │
│  │  • Command definitions & metadata                               │   │
│  │  • Lazy loading support                                         │   │
│  │  • Alias resolution                                             │   │
│  └─────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ User Input
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                          I/O Layer                                       │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                      Terminal Manager                            │   │
│  │  • Raw Mode Input Handling                                      │   │
│  │  • ANSI Escape Sequence Processing                              │   │
│  │  • Keyboard Event Detection (Enter, Esc, Arrow keys)           │   │
│  │  • Slash Command Parsing (/command args)                        │   │
│  │  • Input History & Buffer Management                            │   │
│  │  • Output Stream Control                                        │   │
│  └─────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                       Storage Layer                                      │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                   Config Storage (File-based)                    │   │
│  │  Path: ~/.agentloop/config.json                                 │   │
│  │  Permissions: 0600 (user read/write only)                       │   │
│  │  Contents:                                                      │   │
│  │    {                                                            │   │
│  │      "providers": {                                             │   │
│  │        "anthropic": { "apiKey": "sk-ant-..." },                │   │
│  │        "openai": { "apiKey": "sk-..." },                       │   │
│  │        "google": { "apiKey": "..." },                          │   │
│  │        "deepseek": { "apiKey": "..." }                         │   │
│  │      },                                                         │   │
│  │      "defaultProvider": "anthropic",                            │   │
│  │      "models": { "anthropic": "claude-sonnet-4-20250514" }     │   │
│  │    }                                                            │   │
│  └─────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
```

### Data Flow

```
User Types Input → TerminalManager captures
         ↓
    Parse Input (slash command vs regular message)
         ↓
    CommandDispatcher.receive(parsedInput)
         ↓
    ┌─────────────────────────────────────┐
    │ If slash command:                   │
    │   → Registry.get(commandName)       │
    │   → Execute command handler         │
    │   → Return result/error             │
    │                                     │
    │ If regular message:                 │
    │   → Check provider configured       │
    │   → AgentManager.run(message)       │
    │   → Stream events to UI             │
    └─────────────────────────────────────┘
         ↓
    Update React State via callbacks
         ↓
    App.tsx renders UI
```

### Key Principles

1. **Single Responsibility**
   - TerminalManager: Only I/O, never business logic
   - CommandDispatcher: Only routing, never rendering
   - App.tsx: Only rendering, never parsing

2. **Unidirectional Data Flow**
   - Input: TerminalManager → CommandDispatcher → Registry/Agent
   - Output: Handlers → Callbacks → App.tsx State → Render

3. **Event-Driven Communication**
   - TerminalManager emits parsed input events
   - CommandDispatcher emits command execution events
   - AgentManager emits streaming events (text, tool_use, done)

## Component Design

### 1. Terminal Manager (`src/terminal/manager.ts`)

Handles all low-level terminal I/O, input parsing, and keyboard event detection.

```typescript
export interface TerminalConfig {
  rawMode: boolean
  historySize: number
  autoComplete: boolean
}

export interface ParsedInput {
  type: 'slash_command' | 'regular_message' | 'key_event'
  content?: string
  commandName?: string
  commandArgs?: string
  key?: string  // For keyboard events (Enter, Esc, ArrowUp, etc.)
}

export interface InputHistory {
  items: string[]
  currentIndex: number
  maxItems: number
}

export class TerminalManager {
  private inputBuffer: string = ''
  private history: InputHistory
  private config: TerminalConfig
  
  constructor(config: TerminalConfig) {
    this.config = config
    this.history = { items: [], currentIndex: -1, maxItems: config.historySize }
    
    // Enable raw mode for direct keyboard access
    if (config.rawMode && process.stdin.isTTY) {
      process.stdin.setRawMode(true)
      process.stdin.resume()
      process.stdin.setEncoding('utf8')
    }
  }
  
  // Main input loop - returns parsed input events
  async* getInputStream(): AsyncGenerator<ParsedInput> {
    for await (const chunk of process.stdin) {
      const parsed = this.parseChunk(chunk)
      if (parsed) yield parsed
    }
  }
  
  // Parse raw input chunk
  private parseChunk(chunk: string): ParsedInput | null {
    // Handle special keys
    if (chunk === '\r' || chunk === '\n') {
      return this.handleEnter()
    }
    if (chunk === '\x1b') {  // ESC
      return { type: 'key_event', key: 'escape' }
    }
    if (chunk === '\x1b[A') {  // Arrow Up
      return { type: 'key_event', key: 'arrow_up' }
    }
    if (chunk === '\x1b[B') {  // Arrow Down
      return { type: 'key_event', key: 'arrow_down' }
    }
    if (chunk === '\x03') {  // Ctrl+C
      return { type: 'key_event', key: 'ctrl_c' }
    }
    
    // Handle regular input
    this.inputBuffer += chunk
    
    // Check if current buffer is a slash command
    if (this.inputBuffer.trim().startsWith('/')) {
      const slashParsed = this.parseSlashCommand(this.inputBuffer)
      if (slashParsed) {
        // Don't yield yet - wait for Enter
        // Just update internal state
      }
    }
    
    return null  // Input not complete yet
  }
  
  // Handle Enter key - finalize input
  private handleEnter(): ParsedInput {
    const input = this.inputBuffer.trim()
    this.inputBuffer = ''
    
    // Add to history
    if (input && !this.history.items.includes(input)) {
      this.history.items.push(input)
      if (this.history.items.length > this.history.maxItems) {
        this.history.items.shift()
      }
    }
    
    // Parse final input
    if (input.startsWith('/')) {
      const parsed = this.parseSlashCommand(input)
      if (parsed) {
        return {
          type: 'slash_command',
          commandName: parsed.name,
          commandArgs: parsed.args,
          content: input
        }
      }
    }
    
    return { type: 'regular_message', content: input }
  }
  
  // Parse slash command format: /command-name arg1 arg2 ...
  private parseSlashCommand(input: string): { name: string; args: string } | null {
    const trimmed = input.trim()
    if (!trimmed.startsWith('/')) return null
    
    const withoutSlash = trimmed.slice(1)
    const firstSpace = withoutSlash.indexOf(' ')
    
    if (firstSpace === -1) {
      return { name: withoutSlash.toLowerCase(), args: '' }
    }
    
    return {
      name: withoutSlash.slice(0, firstSpace).toLowerCase(),
      args: withoutSlash.slice(firstSpace + 1).trim()
    }
  }
  
  // History navigation
  navigateHistory(direction: 'up' | 'down'): string | null {
    if (direction === 'up') {
      if (this.history.currentIndex < this.history.items.length - 1) {
        this.history.currentIndex++
        return this.history.items[this.history.currentIndex]
      }
    } else {
      if (this.history.currentIndex > 0) {
        this.history.currentIndex--
        return this.history.items[this.history.currentIndex]
      }
      this.history.currentIndex = -1
      return ''
    }
    return null
  }
  
  // ANSI escape sequence helpers
  static clearScreen(): void {
    process.stdout.write('\x1b[2J\x1b[H')
  }
  
  static hideCursor(): void {
    process.stdout.write('\x1b[?25l')
  }
  
  static showCursor(): void {
    process.stdout.write('\x1b[?25h')
  }
  
  static setColor(color: 'red' | 'green' | 'blue' | 'yellow' | 'cyan'): void {
    const codes = {
      red: '\x1b[31m',
      green: '\x1b[32m',
      blue: '\x1b[34m',
      yellow: '\x1b[33m',
      cyan: '\x1b[36m'
    }
    process.stdout.write(codes[color])
  }
  
  static resetColor(): void {
    process.stdout.write('\x1b[0m')
  }
  
  // Cleanup
  cleanup(): void {
    if (this.config.rawMode && process.stdin.isTTY) {
      process.stdin.setRawMode(false)
      process.stdin.pause()
    }
    TerminalManager.showCursor()
  }
}
```

### 2. Command Dispatcher (`src/commands/dispatcher.ts`)

Routes parsed commands to handlers and manages execution flow.

```typescript
export interface DispatchResult {
  success: boolean
  command?: Command
  result?: LocalCommandResult
  jsx?: React.ReactNode
  error?: string
  shouldRender?: boolean
  shouldQuery?: boolean
}

export interface DispatchContext {
  // UI callbacks
  setMessages: (updater: (prev: Message[]) => Message[]) => void
  setCommandState: (state: CommandState) => void
  setInput: (input: string) => void
  clearInput: () => void
  
  // Provider management
  getCurrentProvider: () => ProviderID
  setProvider: (provider: ProviderID, apiKey: string) => void
  switchProvider: (provider: ProviderID, model?: string) => void
  hasProvider: () => boolean
  
  // Agent management
  runAgent: (message: string) => Promise<void>
  
  // App control
  exit: () => void
}

export class CommandDispatcher {
  private registry: CommandRegistry
  private context: DispatchContext
  
  constructor(registry: CommandRegistry, context: DispatchContext) {
    this.registry = registry
    this.context = context
  }
  
  // Main dispatch method - handles parsed input from TerminalManager
  async dispatch(parsedInput: ParsedInput): Promise<DispatchResult> {
    switch (parsedInput.type) {
      case 'key_event':
        return this.handleKeyEvent(parsedInput.key!)
      
      case 'slash_command':
        return this.handleSlashCommand(parsedInput.commandName!, parsedInput.commandArgs!)
      
      case 'regular_message':
        return this.handleRegularMessage(parsedInput.content!)
      
      default:
        return { success: false, error: 'Unknown input type' }
    }
  }
  
  // Handle keyboard events
  private handleKeyEvent(key: string): DispatchResult {
    switch (key) {
      case 'escape':
        this.context.exit()
        return { success: true, shouldRender: false }
      
      case 'ctrl_c':
        this.context.exit()
        return { success: true, shouldRender: false }
      
      default:
        return { success: false, shouldRender: false }
    }
  }
  
  // Handle slash commands
  private async handleSlashCommand(name: string, args: string): Promise<DispatchResult> {
    // Resolve command (check aliases)
    const command = this.registry.get(name) ?? this.registry.findByAlias(name)
    
    if (!command) {
      return {
        success: false,
        error: `Unknown command: /${name}. Type /help for available commands.`,
        shouldRender: true
      }
    }
    
    // Check if command is enabled
    if (command.isEnabled && !command.isEnabled()) {
      return {
        success: false,
        error: `Command /${name} is currently disabled.`,
        shouldRender: true
      }
    }
    
    // Dispatch based on command type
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
  
  // Execute local command (sync function)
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
  
  // Execute JSX command (renders inline)
  private async executeJSXCommand(command: LocalJSXCommand, args: string): Promise<DispatchResult> {
    const module = await command.load()
    
    const onDone = (result?: string, options?: { shouldQuery?: boolean; nextInput?: string }) => {
      // Clear command state
      this.context.setCommandState({ isActive: false })
      
      // Add result to messages if provided
      if (result) {
        this.context.setMessages(prev => [...prev, {
          role: 'command',
          content: result,
          metadata: { command: command.name }
        }])
      }
      
      // Trigger agent if requested
      if (options?.shouldQuery && options?.nextInput) {
        this.context.runAgent(options.nextInput)
      }
    }
    
    const cmdContext = this.createCommandContext(onDone)
    const jsx = await module.call(onDone, cmdContext, args)
    
    // Set command state for inline rendering
    this.context.setCommandState({
      isActive: true,
      command,
      args,
      jsx
    })
    
    return {
      success: true,
      command,
      jsx,
      shouldRender: true,
      shouldQuery: false
    }
  }
  
  // Execute prompt command (expands to message for AI)
  private async executePromptCommand(command: PromptCommand, args: string): Promise<DispatchResult> {
    const cmdContext = this.createCommandContext()
    const promptBlocks = await command.getPromptForCommand(args, cmdContext)
    
    // Add command input message
    this.context.setMessages(prev => [...prev, {
      role: 'user',
      content: `/${command.name} ${args}`.trim()
    }])
    
    // Run agent with the prompt
    const promptContent = promptBlocks.map(b => b.text).join('\n')
    await this.context.runAgent(promptContent)
    
    return {
      success: true,
      command,
      shouldRender: true,
      shouldQuery: true
    }
  }
  
  // Handle regular message
  private async handleRegularMessage(content: string): Promise<DispatchResult> {
    if (!content.trim()) {
      return { success: false, shouldRender: false }
    }
    
    // Check if provider is configured
    if (!this.context.hasProvider()) {
      return {
        success: false,
        error: 'No AI provider configured. Please run /login first.',
        shouldRender: true
      }
    }
    
    // Add user message
    this.context.setMessages(prev => [...prev, {
      role: 'user',
      content: content
    }])
    
    // Run agent
    await this.context.runAgent(content)
    
    return {
      success: true,
      shouldRender: true,
      shouldQuery: true
    }
  }
  
  // Create command context with callbacks
  private createCommandContext(onDone?: LocalJSXCommandOnDone): CommandContext {
    return {
      setMessages: this.context.setMessages,
      setInput: this.context.setInput,
      clearInput: this.context.clearInput,
      exit: this.context.exit,
      setProvider: this.context.setProvider,
      getCurrentProvider: this.context.getCurrentProvider,
      switchProvider: this.context.switchProvider,
      onDone: onDone ?? (() => {}),
    }
  }
}
```

### 3. Command Registry (`src/commands/registry.ts`)

Central registry for all commands with lazy loading support.

```typescript
// Command types
export type CommandType = 'prompt' | 'local' | 'local-jsx'

// Base command interface
export interface CommandBase {
  name: string
  description: string
  type: CommandType
  aliases?: string[]
  isEnabled?: () => boolean
  isHidden?: boolean
}

// Prompt command - sends text to AI
export interface PromptCommand extends CommandBase {
  type: 'prompt'
  progressMessage: string
  getPromptForCommand(args: string, context: CommandContext): Promise<ContentBlockParam[]>
}

// Local command - runs sync function
export interface LocalCommand extends CommandBase {
  type: 'local'
  call(args: string, context: CommandContext): Promise<LocalCommandResult>
}

// Local JSX command - renders React component inline
export interface LocalJSXCommand extends CommandBase {
  type: 'local-jsx'
  load: () => Promise<{ call: LocalJSXCommandCall }>
}

export type Command = PromptCommand | LocalCommand | LocalJSXCommand

// Registry singleton
class CommandRegistry {
  private commands = new Map<string, Command>()
  
  register(command: Command): void
  get(name: string): Command | undefined
  getAll(): Command[]
  findByAlias(alias: string): Command | undefined
}
```

### 2. Command Context (`src/commands/types.ts`)

Shared context passed to all commands.

```typescript
export interface CommandContext {
  // App state
  setMessages: (updater: (prev: Message[]) => Message[]) => void
  setInput: (input: string) => void
  clearInput: () => void
  exit: () => void
  
  // Provider management
  setProvider: (provider: ProviderID, apiKey: string) => void
  getCurrentProvider: () => ProviderID
  switchProvider: (provider: ProviderID, model?: string) => void
  
  // Command completion callback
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
) => Promise<React.ReactNode>
```

### 3. Config Storage (`src/storage/config.ts`)

File-based configuration storage with secure file permissions.

```typescript
import { readFile, writeFile, mkdir, access } from 'fs/promises'
import { existsSync } from 'fs'
import { join } from 'path'
import { homedir } from 'os'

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
  // Other app settings can be added here
}

// Default config
const DEFAULT_CONFIG: AgentLoopConfig = {
  providers: {},
  defaultProvider: 'anthropic',
  models: {
    anthropic: 'claude-sonnet-4-20250514',
    openai: 'gpt-4o',
    google: 'gemini-2.0-flash',
    deepseek: 'deepseek-chat'
  }
}

// Get config file path
function getConfigPath(): string {
  return join(homedir(), CONFIG_DIR, CONFIG_FILE)
}

// Ensure config directory exists with secure permissions
async function ensureConfigDir(): Promise<void> {
  const configDir = join(homedir(), CONFIG_DIR)
  
  if (!existsSync(configDir)) {
    await mkdir(configDir, { recursive: true, mode: 0o700 })  // rwx------ for dir
  }
}

// Read config file
export async function readConfig(): Promise<AgentLoopConfig> {
  try {
    const configPath = getConfigPath()
    
    if (!existsSync(configPath)) {
      return { ...DEFAULT_CONFIG }
    }
    
    const content = await readFile(configPath, 'utf-8')
    const config = JSON.parse(content)
    
    return { ...DEFAULT_CONFIG, ...config }
  } catch (error) {
    // If read fails, return defaults
    return { ...DEFAULT_CONFIG }
  }
}

// Write config file with secure permissions
export async function writeConfig(config: AgentLoopConfig): Promise<void> {
  await ensureConfigDir()
  
  const configPath = getConfigPath()
  const content = JSON.stringify(config, null, 2)
  
  // Write with 0600 permissions (user read/write only)
  await writeFile(configPath, content, { mode: 0o600 })
}

// Get stored API key for a provider
export async function getStoredApiKey(provider: ProviderID): Promise<string | null> {
  const config = await readConfig()
  return config.providers[provider]?.apiKey ?? null
}

// Save API key for a provider
export async function saveApiKey(provider: ProviderID, apiKey: string): Promise<void> {
  const config = await readConfig()
  
  if (!config.providers[provider]) {
    config.providers[provider] = {}
  }
  
  config.providers[provider]!.apiKey = apiKey
  
  // Set as default provider if no default set
  if (!config.defaultProvider) {
    config.defaultProvider = provider
  }
  
  await writeConfig(config)
}

// Delete API key for a provider
export async function deleteApiKey(provider: ProviderID): Promise<void> {
  const config = await readConfig()
  
  if (config.providers[provider]) {
    delete config.providers[provider]!.apiKey
  }
  
  // Switch default provider if needed
  if (config.defaultProvider === provider) {
    const remainingProviders = Object.keys(config.providers).filter(
      p => config.providers[p as ProviderID]?.apiKey
    ) as ProviderID[]
    
    config.defaultProvider = remainingProviders[0] ?? undefined
  }
  
  await writeConfig(config)
}

// Check if provider has stored API key
export async function hasStoredApiKey(provider: ProviderID): Promise<boolean> {
  const apiKey = await getStoredApiKey(provider)
  return apiKey !== null && apiKey.length > 0
}

// Get all providers with stored credentials
export async function getConfiguredProviders(): Promise<ProviderID[]> {
  const config = await readConfig()
  return Object.entries(config.providers)
    .filter(([_, cfg]) => cfg?.apiKey)
    .map(([provider]) => provider as ProviderID)
}

// Get default provider (first available if no default set)
export async function getDefaultProvider(): Promise<ProviderID | null> {
  const config = await readConfig()
  
  if (config.defaultProvider && config.providers[config.defaultProvider]?.apiKey) {
    return config.defaultProvider
  }
  
  const configured = await getConfiguredProviders()
  return configured[0] ?? null
}

// Set default provider
export async function setDefaultProvider(provider: ProviderID): Promise<void> {
  const config = await readConfig()
  config.defaultProvider = provider
  await writeConfig(config)
}

// Get model for provider
export async function getProviderModel(provider: ProviderID): Promise<string> {
  const config = await readConfig()
  return config.providers[provider]?.model ?? config.models?.[provider] ?? 'default'
}

// Set model for provider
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

// Set custom base URL for provider (for local deployment)
export async function setProviderBaseUrl(provider: ProviderID, baseUrl: string): Promise<void> {
  const config = await readConfig()
  
  if (!config.providers[provider]) {
    config.providers[provider] = {}
  }
  
  config.providers[provider]!.baseUrl = baseUrl
  await writeConfig(config)
}
```

**Security Notes:**
- Config file stored at `~/.agentloop/config.json`
- Directory permissions: `0700` (rwx------)
- File permissions: `0600` (rw-------)
- Only the owner can read/write the config
- API keys are stored in plain text within the file, protected by file system permissions

### 4. Slash Command Parser (`src/utils/slashCommand.ts`)

```typescript
export interface ParsedSlashCommand {
  name: string
  args: string
}

export function parseSlashCommand(input: string): ParsedSlashCommand | null {
  const trimmed = input.trim()
  if (!trimmed.startsWith('/')) return null
  
  const withoutSlash = trimmed.slice(1)
  const firstSpace = withoutSlash.indexOf(' ')
  
  if (firstSpace === -1) {
    return { name: withoutSlash, args: '' }
  }
  
  return {
    name: withoutSlash.slice(0, firstSpace),
    args: withoutSlash.slice(firstSpace + 1).trim()
  }
}

export function isSlashCommand(input: string): boolean {
  return input.trim().startsWith('/')
}
```

### 5. Commands Index (`src/commands/index.ts`)

Central command exports and registration.

```typescript
import { CommandRegistry } from './registry.js'

// Import all commands
import login from './login/index.js'
import logout from './logout/index.js'
import help from './help/index.js'
import clear from './clear/index.js'
import exit from './exit/index.js'
import provider from './provider/index.js'
import model from './model/index.js'

// Initialize registry
const registry = new CommandRegistry()

export function initializeCommands(): void {
  registry.register(login())
  registry.register(logout())
  registry.register(help())
  registry.register(clear())
  registry.register(exit())
  registry.register(provider())
  registry.register(model())
}

export function getCommand(name: string): Command | undefined {
  return registry.get(name)
}

export function getAllCommands(): Command[] {
  return registry.getAll()
}

export { registry }
```

### 6. Built-in Commands

#### `/login` - Local JSX Command

Renders inline form for API key input with provider selection.

```typescript
// src/commands/login/index.ts
export default function login(): LocalJSXCommand {
  return {
    type: 'local-jsx',
    name: 'login',
    description: 'Authenticate with your API provider',
    load: () => import('./login.js'),
  }
}

// src/commands/login/login.tsx
export async function call(
  onDone: LocalJSXCommandOnDone,
  context: CommandContext,
  args: string
): Promise<React.ReactNode> {
  return <LoginWizard onDone={onDone} context={context} initialProvider={args} />
}

function LoginWizard({ onDone, context, initialProvider }) {
  const [step, setStep] = useState<'provider' | 'key' | 'validating' | 'done'>('provider')
  const [selectedProvider, setSelectedProvider] = useState<ProviderID>(initialProvider || 'anthropic')
  const [apiKey, setApiKey] = useState('')
  const [error, setError] = useState<string | null>(null)
  
  const handleProviderSelect = (provider: ProviderID) => {
    setSelectedProvider(provider)
    setStep('key')
  }
  
  const handleSubmit = async () => {
    if (!apiKey.trim()) {
      setError('Please enter an API key')
      return
    }
    
    setStep('validating')
    setError(null)
    
    const trimmedKey = apiKey.trim()
    const isValid = await validateApiKey(selectedProvider, trimmedKey)
    
    if (isValid) {
      await saveApiKey(selectedProvider, trimmedKey)
      context.setProvider(selectedProvider, trimmedKey)
      setStep('done')
      onDone(`✓ Successfully authenticated with ${selectedProvider}`, { shouldQuery: false })
    } else {
      setError('Invalid API key. Please check and try again.')
      setStep('key')
    }
  }
  
  // Render wizard UI based on step
  // ...
}
```

#### `/logout` - Local Command

```typescript
// src/commands/logout/index.ts
export default function logout(): LocalCommand {
  return {
    type: 'local',
    name: 'logout',
    description: 'Remove stored API credentials',
    call: async (args, context) => {
      const provider = context.getCurrentProvider()
      await deleteApiKey(provider)
      return { type: 'text', value: `✓ Logged out from ${provider}` }
    }
  }
}
```

#### `/help` - Local JSX Command

```typescript
export default function help(): LocalJSXCommand {
  return {
    type: 'local-jsx',
    name: 'help',
    description: 'Show available commands and usage',
    load: () => import('./help.js'),
  }
}

// Renders scrollable list of all commands with descriptions
```

#### `/clear` - Local Command

```typescript
export default function clear(): LocalCommand {
  return {
    type: 'local',
    name: 'clear',
    description: 'Clear the conversation history',
    call: async (args, context) => {
      context.setMessages(() => [])
      return { type: 'skip' }
    }
  }
}
```

#### `/exit` - Local Command

```typescript
export default function exit(): LocalCommand {
  return {
    type: 'local',
    name: 'exit',
    description: 'Exit AgentLoop',
    aliases: ['quit'],
    call: async (args, context) => {
      context.exit()
      return { type: 'skip' }
    }
  }
}
```

#### `/provider` - Local JSX Command

Switch between providers (anthropic, openai, google, deepseek).

```typescript
export default function provider(): LocalJSXCommand {
  return {
    type: 'local-jsx',
    name: 'provider',
    description: 'Switch AI provider',
    load: () => import('./provider.js'),
  }
}
```

#### `/model` - Local JSX Command

Switch model for current provider.

```typescript
export default function model(): LocalJSXCommand {
  return {
    type: 'local-jsx',
    name: 'model',
    description: 'Change the AI model',
    load: () => import('./model.js'),
  }
}
```

### 7. Simplified App.tsx (Rendering Only)

Pure UI component - no input parsing, only renders state updates from Dispatcher.

```typescript
interface AppProps {
  initialMessage?: string
}

interface Message {
  role: 'user' | 'assistant' | 'tool' | 'system' | 'command'
  content: string
  metadata?: { 
    tool?: string
    isError?: boolean
    command?: string
    commandResult?: LocalCommandResult
  }
}

interface CommandState {
  isActive: boolean
  command?: Command
  args?: string
  jsx?: React.ReactNode
}

interface AppState {
  messages: Message[]
  input: string
  isRunning: boolean
  error: string | null
  commandState: CommandState
  provider: ProviderID | null
  model: string
}

const App: React.FC<AppProps> = ({ initialMessage }) => {
  // React state - purely for rendering
  const [state, setState] = useState<AppState>({
    messages: [],
    input: '',
    isRunning: false,
    error: null,
    commandState: { isActive: false },
    provider: null,
    model: 'claude-sonnet-4-20250514'
  })
  
  // Initialize TerminalManager and Dispatcher on mount
  useEffect(() => {
    initializeSystem()
  }, [])
  
  async function initializeSystem() {
    // Create TerminalManager (I/O layer)
    const terminal = new TerminalManager({
      rawMode: true,
      historySize: 100,
      autoComplete: true
    })
    
    // Create Dispatcher context (logic layer callbacks)
    const dispatchContext: DispatchContext = {
      setMessages: (updater) => setState(prev => ({ ...prev, messages: updater(prev.messages) })),
      setCommandState: (cmdState) => setState(prev => ({ ...prev, commandState: cmdState })),
      setInput: (input) => setState(prev => ({ ...prev, input })),
      clearInput: () => setState(prev => ({ ...prev, input: '' })),
      
      getCurrentProvider: () => state.provider ?? 'anthropic',
      setProvider: (provider, apiKey) => {
        setState(prev => ({ ...prev, provider }))
        // Initialize provider adapter in registry
      },
      switchProvider: (provider, model) => {
        setState(prev => ({ ...prev, provider, model: model ?? prev.model }))
      },
      hasProvider: () => state.provider !== null || !!process.env.ANTHROPIC_API_KEY,
      
      runAgent: async (message) => {
        setState(prev => ({ ...prev, isRunning: true, error: null }))
        await executeAgentLoop(message)
        setState(prev => ({ ...prev, isRunning: false }))
      },
      
      exit: () => {
        terminal.cleanup()
        process.exit(0)
      }
    }
    
    // Create CommandDispatcher (logic layer)
    const dispatcher = new CommandDispatcher(registry, dispatchContext)
    
    // Start input stream from TerminalManager
    const inputStream = terminal.getInputStream()
    
    // Process input events
    for await (const parsed of inputStream) {
      // Route to Dispatcher
      const result = await dispatcher.dispatch(parsed)
      
      // Handle errors
      if (result.error) {
        setState(prev => ({
          ...prev,
          error: result.error,
          messages: [...prev.messages, {
            role: 'system',
            content: result.error,
            metadata: { isError: true }
          }]
        }))
      }
      
      // Clear error after showing
      setTimeout(() => setState(prev => ({ ...prev, error: null })), 5000)
    }
    
    // Check for initial setup
    checkInitialSetup(dispatcher)
  }
  
  async function checkInitialSetup(dispatcher: CommandDispatcher) {
    const providers: ProviderID[] = ['anthropic', 'openai', 'google', 'deepseek']
    const hasAnyKey = await Promise.any(
      providers.map(async p => await hasStoredApiKey(p))
    ).catch(() => false)
    
    if (!hasAnyKey && !process.env.ANTHROPIC_API_KEY && !process.env.OPENAI_API_KEY) {
      // Show welcome message
      setState(prev => ({
        ...prev,
        messages: [{
          role: 'system',
          content: 'Welcome to AgentLoop! To get started, authenticate with an AI provider.'
        }]
      }))
      
      // Auto-trigger login
      await dispatcher.dispatch({
        type: 'slash_command',
        commandName: 'login',
        commandArgs: '',
        content: '/login'
      })
    }
  }
  
  async function executeAgentLoop(message: string) {
    // AgentLoop execution logic
    // Streaming events are captured and rendered via state updates
  }
  
  // RENDER - Pure UI, no logic
  return (
    <Box flexDirection="column" padding={1} height="100%">
      {/* Header - Provider info */}
      <Box marginBottom={1}>
        <Text bold color="cyan">AgentLoop CLI</Text>
        {state.provider && (
          <>
            <Text dimColor> | Provider: </Text>
            <Text color="yellow">{state.provider}</Text>
            <Text dimColor> | Model: </Text>
            <Text color="yellow">{state.model}</Text>
          </>
        )}
      </Box>
      
      {/* Messages */}
      <Box flexDirection="column" flexGrow={1} marginBottom={1}>
        {state.messages.length === 0 && (
          <Text dimColor>
            Type your message or use commands like /login, /help, /provider
          </Text>
        )}
        
        {state.messages.map((msg, i) => (
          <Box key={i} marginBottom={1} flexDirection="column">
            {msg.role === 'user' && (
              <Box>
                <Text bold color="green">You: </Text>
                <Text>{msg.content}</Text>
              </Box>
            )}
            {msg.role === 'assistant' && (
              <Box>
                <Text bold color="blue">Assistant: </Text>
                <Text>{msg.content}</Text>
              </Box>
            )}
            {msg.role === 'tool' && (
              <Box marginLeft={2}>
                <Text dimColor color={msg.metadata?.isError ? 'red' : 'gray'}>
                  {msg.metadata?.tool ? `▸ ${msg.metadata.tool}: ` : '▸ '}
                  {msg.content}
                </Text>
              </Box>
            )}
            {msg.role === 'system' && (
              <Box>
                <Text dimColor color={msg.metadata?.isError ? 'red' : 'cyan'}>
                  {msg.content}
                </Text>
              </Box>
            )}
            {msg.role === 'command' && (
              <Box>
                <Text color="magenta">▸ {msg.content}</Text>
              </Box>
            )}
          </Box>
        ))}
      </Box>
      
      {/* Active command JSX rendering */}
      {state.commandState.isActive && state.commandState.jsx && (
        <Box marginBottom={1} borderStyle="round" borderColor="cyan">
          {state.commandState.jsx}
        </Box>
      )}
      
      {/* Status indicators */}
      {state.isRunning && (
        <Box marginBottom={1}>
          <Text color="yellow">●</Text>
          <Text dimColor> Thinking...</Text>
        </Box>
      )}
      
      {state.error && (
        <Box marginBottom={1}>
          <Text color="red">Error: {state.error}</Text>
        </Box>
      )}
      
      {/* Input field - handled by Ink's TextInput */}
      {!state.isRunning && !state.commandState.isActive && (
        <Box>
          <Text bold color="green">{'>'} </Text>
          <TextInput
            value={state.input}
            onChange={(value) => setState(prev => ({ ...prev, input: value })}
            onSubmit={() => {
              // Input submission handled by TerminalManager
              // This just clears visual state
              setState(prev => ({ ...prev, input: '' }))
            }}
          />
        </Box>
      )}
    </Box>
  )
}

export default App
```

**Key Changes from Original Design:**

1. **No Input Parsing** - App.tsx no longer parses slash commands
2. **No Command Execution Logic** - Dispatcher handles all routing
3. **Pure State Management** - Only updates state for rendering
4. **TerminalManager Integration** - Input stream managed externally
5. **Dispatcher Callbacks** - Logic layer controls state updates
            if (options?.shouldQuery && options?.nextInput) {
              runAgent(options.nextInput)
            }
          },
          createCommandContext(),
          args
        )
        setCommandState({ isActive: true, command, args, jsx })
        break
      }
      
      case 'prompt': {
        // Prompt commands expand to messages sent to the AI
        const promptBlocks = await command.getPromptForCommand(args, createCommandContext())
        // Add to messages and trigger AI
        break
      }
    }
  }
  
  // Handle user input submission
  const handleSubmit = () => {
    if (!input.trim() || isRunning) return
    
    // Check if it's a slash command
    const slashCommand = parseSlashCommand(input)
    if (slashCommand) {
      setMessages(prev => [...prev, {
        role: 'user',
        content: input
      }])
      setInput('')
      executeSlashCommand(slashCommand.name, slashCommand.args)
      return
    }
    
    // Regular message - check if we have a provider
    if (!hasActiveProvider()) {
      setMessages(prev => [...prev, {
        role: 'system',
        content: 'No AI provider configured. Please run /login first.',
        metadata: { isError: true }
      }])
      return
    }
    
    // Send to agent
    runAgent(input)
  }
  
  function createCommandContext(): CommandContext {
    return {
      setMessages,
      setInput,
      clearInput: () => setInput(''),
      exit,
      setProvider: (provider, apiKey) => {
        // Initialize provider adapter
      },
      getCurrentProvider: () => getCurrentProvider(),
      switchProvider: (provider, model) => {
        switchProvider(provider, model)
      },
      onDone: () => {}, // Set during command execution
    }
  }
  
  // ... rest of render with commandState.jsx rendering
}
```

## Data Flow

### 1. User Types `/login`

```
User Input: "/login"
    ↓
App.tsx handleSubmit()
    ↓
parseSlashCommand() → { name: 'login', args: '' }
    ↓
getCommand('login') → LocalJSXCommand
    ↓
command.load() → imports login.tsx
    ↓
module.call(onDone, context, args)
    ↓
setCommandState({ isActive: true, jsx: <LoginWizard /> })
    ↓
App.tsx renders LoginWizard inline in the conversation
    ↓
User enters API key, clicks submit
    ↓
LoginWizard validates, saves to keyring
    ↓
onDone('✓ Authenticated', { shouldQuery: false })
    ↓
CommandState cleared, success message added to chat
```

### 2. User Types Regular Message (No API Key)

```
User Input: "Hello"
    ↓
App.tsx handleSubmit()
    ↓
isSlashCommand() → false
    ↓
hasActiveProvider() → false
    ↓
Show error: "No AI provider configured. Please run /login first."
```

### 3. First Launch (No Credentials)

```
App mounts
    ↓
checkInitialSetup()
    ↓
hasStoredApiKey() → false for all providers
    ↓
No env vars set
    ↓
Add welcome system message
    ↓
Auto-trigger executeSlashCommand('login', '')
    ↓
LoginWizard renders inline
```

## File Structure

```
src/
├── terminal/                    # I/O Layer
│   ├── manager.ts              # TerminalManager class
│   ├── types.ts                # Terminal types (ParsedInput, etc.)
│   └── ansi.ts                 # ANSI escape sequence utilities
├── commands/                    # Logic Layer - Commands
│   ├── index.ts                # Command initialization, exports
│   ├── registry.ts             # CommandRegistry class
│   ├── dispatcher.ts           # CommandDispatcher class
│   ├── types.ts                # Command type definitions
│   ├── login/
│   │   ├── index.ts            # Command definition
│   │   └── login.tsx           # LoginWizard component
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
│   └── model/
│       ├── index.ts
│       └── model.tsx
├── agent/                       # Logic Layer - Agent Management
│   ├── manager.ts              # AgentManager class
│   └── context.ts              # Agent context builder
├── storage/                     # Storage Layer
│   ├── config.ts               # Config file management (API keys, settings)
│   └── history.ts              # Input history
├── utils/                       # Shared Utilities
│   ├── validation.ts           # API key validation
│   └── logger.ts               # Logging utilities
└── components/                  # Application Layer - UI
    ├── App.tsx                 # Main app (rendering only)
    ├── MessageList.tsx         # Message display component
    ├── InputField.tsx          # Input field component
    └── Header.tsx              # Header component
```

## Security Considerations

1. **File Permissions**: Config file stored with `0600` permissions (user read/write only)
2. **Directory Permissions**: Config directory `~/.agentloop` with `0700` permissions
3. **Input Masking**: API key input shows `*` characters
4. **Validation**: Keys validated before storage (test API call)
5. **Plain Text Warning**: API keys stored in plain text within config file, protected by file system permissions
6. **Environment Variables**: Support reading from `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, etc. with higher priority than config file

## Config File Structure

**Location**: `~/.agentloop/config.json`

```json
{
  "providers": {
    "anthropic": {
      "apiKey": "sk-ant-api03-...",
      "model": "claude-sonnet-4-20250514",
      "baseUrl": "https://api.anthropic.com"
    },
    "openai": {
      "apiKey": "sk-...",
      "model": "gpt-4o"
    }
  },
  "defaultProvider": "anthropic",
  "models": {
    "anthropic": "claude-sonnet-4-20250514",
    "openai": "gpt-4o",
    "google": "gemini-2.0-flash",
    "deepseek": "deepseek-chat"
  }
}
```

## Error Handling

1. **Config file corrupted**: Show error, offer to reset config
2. **Invalid API key**: Show inline error, allow retry
3. **Network failure during validation**: Retry with exponential backoff
4. **Provider unavailable**: Show helpful error message
5. **Permission denied**: Warn user if config file permissions are too open

## Future Extensions

1. **Prompt Commands**: Skills that expand to prompts for the AI
2. **Command Completion**: Tab completion for command names
3. **Command History**: Recent commands in typeahead
4. **Plugin Commands**: Dynamically loaded from plugins
5. **Conditional Rendering**: Commands shown/hidden based on context

## Success Criteria

- [ ] App always renders UI, never exits early
- [ ] `/login` renders inline form with provider selection
- [ ] API keys stored in config file (`~/.agentloop/config.json`)
- [ ] Config file has secure permissions (`0600`)
- [ ] `/logout` removes stored credentials
- [ ] `/help` shows all available commands
- [ ] `/clear` clears conversation history
- [ ] `/exit` quits the application
- [ ] `/provider` switches between providers
- [ ] `/model` changes the active model
- [ ] Onboarding shows automatically when no credentials
- [ ] Regular messages blocked until provider configured
