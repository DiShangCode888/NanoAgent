# AgentLoop Command System Design

> Full Claude Code-style command registry with slash commands and local-jsx rendering

## Overview

Replace the simple input-based interaction with a comprehensive command system that supports:
- Slash commands (`/login`, `/help`, `/clear`, etc.)
- Local JSX commands that render inline UI (for `/login` form, `/help` menu)
- Command registry with metadata and lazy loading
- Interactive onboarding when no API key is configured
- File-based credential storage with secure permissions

## Goals

1. **Always render UI first** - Never exit early, even without API key
2. **Slash command system** - User types `/command` to trigger actions
3. **Inline rendering** - Commands can render React components in the conversation
4. **Extensible registry** - Easy to add new commands
5. **Secure persistence** - API keys stored in config file with 0600 permissions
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
│  │  │ provider │ │  model   │ │   exit   │ │  resume  │            │   │
│  │  └──────────┘ └──────────┘ └──────────┘ └──────────┘            │   │
│  │  • Command definitions & metadata                               │   │
│  │  • Alias resolution                                             │   │
│  │  • Lazy loading support                                         │   │
│  │  • Command execution routing                                    │   │
│  └─────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ State Updates
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      Components Layer                                    │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                      UI Components                                │   │
│  │  • Message (UserMessage, AssistantMessage, ToolMessage...)      │   │
│  │  • StatusLine (model, tokens, cost, context)                    │   │
│  │  • SearchBox (reusable selection component)                     │   │
│  │  • ToolProgress (tool execution indicator)                      │   │
│  │  • Content Blocks (TextBlock, ThinkingBlock, ToolUseBlock)      │   │
│  └─────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      Utilities Layer                                    │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    Terminal Utilities                            │   │
│  │  • ANSI escape sequences (clearScreen, colors, cursor)         │   │
│  │  • InputHistory class (command history management)              │   │
│  │  • NO raw mode or direct stdin handling                         │   │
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
User Types Input → Ink's TextInput captures
         ↓
    handleSubmit() in App.tsx
         ↓
    Parse Input (slash command vs regular message)
         ↓
    CommandDispatcher.dispatchSlashCommand() or dispatchMessage()
         ↓
    ┌─────────────────────────────────────┐
    │ If slash command:                   │
    │   → Registry.get(commandName)       │
    │   → Execute command handler         │
    │   → Return result/error/jsx         │
    │                                     │
    │ If regular message:                 │
    │   → Check provider configured       │
    │   → AgentLoop.run(message)          │
    │   → Stream events to UI             │
    └─────────────────────────────────────┘
         ↓
    Update React State via setState
         ↓
    App.tsx renders UI
```

### Key Principles

1. **Single Responsibility**
   - App.tsx: Handles UI rendering + input via Ink hooks
   - CommandDispatcher: Only routing, never rendering
   - Commands: Only logic, delegated to handlers

2. **Unidirectional Data Flow**
   - Input: Ink TextInput → handleSubmit → Dispatcher
   - Output: Handlers → setState → Render

3. **Event-Driven Communication**
   - User input captured by Ink's useInput/TextInput
   - CommandDispatcher routes commands to handlers
   - AgentLoop emits streaming events (text, tool_use, done)

## Component Design

### 1. Terminal Utilities (`src/terminal/ansi.ts`)

Pure utility functions for terminal output. **Input handling is delegated to Ink.**

> **Architecture Decision**: Ink already handles raw mode input via `useInput` and `TextInput`. We do NOT create a separate input system. TerminalManager is a utility class for ANSI escape sequences only.

```typescript
// ANSI escape sequence utilities - NO input handling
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
      magenta: '\x1b[35m'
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
  }
}

// Input history manager - used by App.tsx, NOT a separate input system
export class InputHistory {
  private items: string[] = []
  private currentIndex: number = -1
  private maxItems: number
  
  constructor(maxItems: number = 100) {
    this.maxItems = maxItems
  }
  
  add(item: string): void {
    if (!item.trim() || this.items.includes(item)) return
    this.items.push(item)
    if (this.items.length > this.maxItems) {
      this.items.shift()
    }
    this.currentIndex = this.items.length // Reset to "after newest"
  }
  
  // Up = older (lower index), Down = newer (higher index)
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
      // Reached bottom - return empty string to clear input
      this.currentIndex = this.items.length
      return ''
    }
    return null
  }
  
  reset(): void {
    this.currentIndex = this.items.length
  }
}
```

### 2. Slash Command Parser (`src/utils/slashCommand.ts`)

```typescript
export interface ParsedSlashCommand {
  name: string
  args: string
}

export function parseSlashCommand(input: string): ParsedSlashCommand | null {
  const trimmed = input.trim()
  if (!trimmed.startsWith('/')) return null
  
  const withoutSlash = trimmed.slice(1)
  // Split on whitespace to handle multiple spaces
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

### 3. API Key Validation (`src/utils/validation.ts`)

Validates API keys by making a minimal test request to the provider.

```typescript
import Anthropic from '@anthropic-ai/sdk'
import OpenAI from 'openai'
import type { ProviderID } from '../types/provider.js'
import { getProviderBaseUrl } from '../storage/config.js'

// Validate API key by making a minimal test request
export async function validateApiKey(provider: ProviderID, apiKey: string): Promise<boolean> {
  try {
    switch (provider) {
      case 'anthropic': {
        const baseUrl = await getProviderBaseUrl('anthropic')
        const client = new Anthropic({ apiKey, baseURL: baseUrl })
        // Minimal test request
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
        // Google validation using fetch to Generative Language API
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
  } catch (error) {
    // Invalid key or network error
    return false
  }
}
```

### 4. Command Dispatcher (`src/commands/dispatcher.ts`)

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
  
  // Main method for App.tsx - dispatch slash command
  async dispatchSlashCommand(name: string, args: string): Promise<DispatchResult> {
    return this.handleSlashCommand(name, args)
  }
  
  // Main method for App.tsx - dispatch regular message
  async dispatchMessage(content: string): Promise<DispatchResult> {
    return this.handleRegularMessage(content)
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
    
    // Set command state for inline rendering with cancel support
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
    // ContentBlockParam is a union type from @anthropic-ai/sdk
    // Extract text from text blocks, ignore other types (images, etc.)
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

### 5. Command Registry (`src/commands/registry.ts`)

Central registry for all commands with lazy loading support.

```typescript
import type { ContentBlockParam } from '@anthropic-ai/sdk/resources/messages.js'
import type { ProviderID } from '../types/provider.js'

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

// Registry singleton with full implementation
class CommandRegistry {
  private commands = new Map<string, Command>()
  
  register(command: Command): void {
    this.commands.set(command.name, command)
    // Also register aliases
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

// Singleton instance
export const registry = new CommandRegistry()

// Helper functions for convenience
export function getCommand(name: string): Command | undefined {
  return registry.get(name)
}

export function getAllCommands(): Command[] {
  return registry.getAll()
}
```

### 6. Command Context (`src/commands/types.ts`)

Shared context passed to all commands.

```typescript
import type { ProviderID } from '../types/provider.js'
import type { Message } from '../types/message.js'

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

// Command state for inline JSX rendering
export interface CommandState {
  isActive: boolean
  command?: Command
  args?: string
  jsx?: React.ReactNode
  cancelRef?: { cancelled: boolean }  // For ESC cancellation
}
```

### 7. Config Storage (`src/storage/config.ts`)

File-based configuration storage with secure file permissions.

```typescript
import { readFile, writeFile, mkdir, access } from 'fs/promises'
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

// Get custom base URL for provider
export async function getProviderBaseUrl(provider: ProviderID): Promise<string | undefined> {
  const config = await readConfig()
  return config.providers[provider]?.baseUrl
}
```

**Security Notes:**
- Config file stored at `~/.agentloop/config.json`
- Directory permissions: `0700` (rwx------)
- File permissions: `0600` (rw-------)
- Only the owner can read/write the config
- API keys are stored in plain text within the file, protected by file system permissions

### 8. Session Storage (`src/storage/session.ts`)

Persists conversation history and supports session resumption.

```typescript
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

// Get sessions directory path
function getSessionsDir(): string {
  return join(homedir(), SESSIONS_DIR)
}

// Ensure sessions directory exists
async function ensureSessionsDir(): Promise<void> {
  const dir = getSessionsDir()
  if (!existsSync(dir)) {
    await mkdir(dir, { recursive: true, mode: 0o700 })
  }
}

// Generate session ID (timestamp-based)
export function generateSessionId(): string {
  return new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19)
}

// Save session to file
export async function saveSession(session: Session): Promise<void> {
  await ensureSessionsDir()
  const filePath = join(getSessionsDir(), `${session.id}.json`)
  await writeFile(filePath, JSON.stringify(session, null, 2), { mode: 0o600 })
}

// Load session from file
export async function loadSession(sessionId: string): Promise<Session | null> {
  const filePath = join(getSessionsDir(), `${sessionId}.json`)
  if (!existsSync(filePath)) return null
  
  const content = await readFile(filePath, 'utf-8')
  return JSON.parse(content) as Session
}

// Delete session
export async function deleteSession(sessionId: string): Promise<void> {
  const filePath = join(getSessionsDir(), `${sessionId}.json`)
  if (existsSync(filePath)) {
    await unlink(filePath)
  }
}

// List all sessions (metadata only, no messages)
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
  
  // Sort by updatedAt descending (most recent first)
  return sessions.sort((a, b) => 
    new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime()
  )
}

// Create new session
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

// Update session with new message
export async function appendMessage(
  sessionId: string,
  message: Message
): Promise<void> {
  const session = await loadSession(sessionId)
  if (!session) return
  
  session.messages.push(message)
  session.messageCount = session.messages.length
  session.updatedAt = new Date().toISOString()
  
  // Auto-generate title from first user message
  if (!session.title && message.role === 'user') {
    session.title = message.content.slice(0, 50) + (message.content.length > 50 ? '...' : '')
  }
  
  await saveSession(session)
}

// Get most recent session
export async function getMostRecentSession(): Promise<Session | null> {
  const sessions = await listSessions()
  if (sessions.length === 0) return null
  return loadSession(sessions[0]!.id)
}
```

**Session File Structure:**

```
~/.agentloop/sessions/
├── 2026-04-05T12-30-45.json
├── 2026-04-05T15-22-10.json
└── 2026-04-05T18-45-33.json
```

Each session file contains:
```json
{
  "id": "2026-04-05T12-30-45",
  "title": "Help me write a script...",
  "provider": "anthropic",
  "model": "claude-sonnet-4-20250514",
  "createdAt": "2026-04-05T12:30:45.000Z",
  "updatedAt": "2026-04-05T12:35:22.000Z",
  "messageCount": 8,
  "messages": [
    { "role": "user", "content": "..." },
    { "role": "assistant", "content": "..." }
  ]
}
```

### 9. Commands Index (`src/commands/index.ts`)

Central command exports and registration.

```typescript
// Import the singleton registry instance
import { registry } from './registry.js'
import type { Command } from './types.js'

// Import all commands
import login from './login/index.js'
import logout from './logout/index.js'
import help from './help/index.js'
import clear from './clear/index.js'
import exit from './exit/index.js'
import provider from './provider/index.js'
import model from './model/index.js'
import resume from './resume/index.js'
import history from './history/index.js'
import newSession from './new/index.js'

// Register all commands with the singleton registry
export function initializeCommands(): void {
  registry.register(login())
  registry.register(logout())
  registry.register(help())
  registry.register(clear())
  registry.register(exit())
  registry.register(provider())
  registry.register(model())
  registry.register(resume())
  registry.register(history())
  registry.register(newSession())
}

// Re-export registry and types
export { registry }
export { getCommand, getAllCommands } from './registry.js'
```

### 10. Built-in Commands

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
import React, { useState } from 'react'
import { Box, Text } from 'ink'
import TextInput from 'ink-text-input'
import { validateApiKey } from '../../utils/validation.js'
import { saveApiKey } from '../../storage/config.js'
import type { LocalJSXCommandOnDone, CommandContext } from '../types.js'
import type { ProviderID } from '../../types/provider.js'

interface LoginWizardProps {
  onDone: LocalJSXCommandOnDone
  context: CommandContext
  initialProvider?: string
}

export async function call(
  onDone: LocalJSXCommandOnDone,
  context: CommandContext,
  args: string
): Promise<React.ReactNode> {
  return <LoginWizard onDone={onDone} context={context} initialProvider={args} />
}

function LoginWizard({ onDone, context, initialProvider }: LoginWizardProps) {
  const [step, setStep] = useState<'provider' | 'key' | 'validating' | 'done'>('provider')
  const [selectedProvider, setSelectedProvider] = useState<ProviderID>(
    (initialProvider as ProviderID) || 'anthropic'
  )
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
import { deleteApiKey } from '../../storage/config.js'
import type { LocalCommand } from '../types.js'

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

#### `/resume` - Local JSX Command

Resume a previous conversation session.

```typescript
// src/commands/resume/index.ts
export default function resume(): LocalJSXCommand {
  return {
    type: 'local-jsx',
    name: 'resume',
    description: 'Resume a previous conversation',
    load: () => import('./resume.js'),
  }
}

// src/commands/resume/resume.tsx
import React, { useState, useEffect } from 'react'
import { Box, Text, useInput } from 'ink'
import { listSessions, loadSession } from '../../storage/session.js'
import type { SessionMeta, Session } from '../../storage/session.js'
import type { LocalJSXCommandOnDone, CommandContext } from '../types.js'

interface ResumeWizardProps {
  onDone: LocalJSXCommandOnDone
  context: CommandContext
  sessionId?: string
}

export async function call(
  onDone: LocalJSXCommandOnDone,
  context: CommandContext,
  args: string
): Promise<React.ReactNode> {
  return <ResumeWizard onDone={onDone} context={context} sessionId={args} />
}

function ResumeWizard({ onDone, context, sessionId }: ResumeWizardProps) {
  const [sessions, setSessions] = useState<SessionMeta[]>([])
  const [selectedIndex, setSelectedIndex] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  
  useEffect(() => {
    loadSessions()
  }, [])
  
  // Keyboard navigation
  useInput((input, key) => {
    if (key.upArrow) {
      setSelectedIndex(prev => Math.max(0, prev - 1))
    }
    if (key.downArrow) {
      setSelectedIndex(prev => Math.min(sessions.length - 1, prev + 1))
    }
    if (key.return && sessions[selectedIndex]) {
      handleResume(sessions[selectedIndex]!.id)
    }
    if (key.escape) {
      onDone('Resume cancelled')
    }
  }, { isActive: !loading && sessions.length > 0 })
  
  async function loadSessions() {
    // If sessionId provided, load directly
    if (sessionId) {
      await handleResume(sessionId)
      return
    }
    
    const list = await listSessions()
    setSessions(list)
    setLoading(false)
    
    if (list.length === 0) {
      setError('No previous sessions found. Start a new conversation.')
      setTimeout(() => onDone(''), 2000)
    }
  }
  
  async function handleResume(id: string) {
    const session = await loadSession(id)
    if (!session) {
      setError('Session not found')
      return
    }
    
    // Restore messages to context
    context.setMessages(() => session.messages)
    context.switchProvider(session.provider, session.model)
    onDone(`✓ Resumed: ${session.title}`, { shouldQuery: false })
  }
  
  // Format date for display
  function formatDate(dateStr: string): string {
    const date = new Date(dateStr)
    const now = new Date()
    const diffMs = now.getTime() - date.getTime()
    const diffMins = Math.floor(diffMs / 60000)
    const diffHours = Math.floor(diffMs / 3600000)
    const diffDays = Math.floor(diffMs / 86400000)
    
    if (diffMins < 1) return 'Just now'
    if (diffMins < 60) return `${diffMins}m ago`
    if (diffHours < 24) return `${diffHours}h ago`
    if (diffDays < 7) return `${diffDays}d ago`
    return date.toLocaleDateString()
  }
  
  if (loading) {
    return <Text dimColor>Loading sessions...</Text>
  }
  
  if (error) {
    return <Text color="yellow">{error}</Text>
  }
  
  if (sessions.length === 0) {
    return <Text dimColor>No previous sessions found.</Text>
  }
  
  return (
    <Box flexDirection="column">
      <Text bold color="cyan">Select a session to resume:</Text>
      <Text dimColor> ↑↓ Navigate | Enter Select | Esc Cancel</Text>
      <Text> </Text>
      
      {sessions.map((session, index) => (
        <Box key={session.id} marginLeft={1}>
          <Text color={index === selectedIndex ? 'cyan' : undefined}>
            {index === selectedIndex ? '▸ ' : '  '}
          </Text>
          <Box flexDirection="column">
            <Text 
              bold={index === selectedIndex}
              color={index === selectedIndex ? 'white' : 'gray'}
            >
              {session.title || 'Untitled session'}
            </Text>
            <Text dimColor>
              {formatDate(session.updatedAt)} · {session.messageCount} messages · {session.provider}
            </Text>
          </Box>
        </Box>
      ))}
      
      {sessions.length === 0 && (
        <Text dimColor>No sessions found</Text>
      )}
    </Box>
  )
}
```

#### `/history` - Local JSX Command

View and manage conversation history.

```typescript
// src/commands/history/index.ts
export default function history(): LocalJSXCommand {
  return {
    type: 'local-jsx',
    name: 'history',
    description: 'View conversation history',
    load: () => import('./history.js'),
  }
}
```

#### `/new` - Local Command

Start a new conversation session.

```typescript
// src/commands/new/index.ts
export default function newSession(): LocalCommand {
  return {
    type: 'local',
    name: 'new',
    description: 'Start a new conversation',
    call: async (args, context) => {
      context.setMessages(() => [])
      return { type: 'text', value: 'Started new conversation.' }
    }
  }
}
```

### 11. App.tsx (Ink-based UI with Command Support)

> **Key Architecture Decision**: Use Ink's `useInput` and `TextInput` for all input handling. Do NOT use raw mode or separate input systems. This avoids the TerminalManager/Ink conflict.

```typescript
import React, { useState, useEffect, useCallback, useRef } from 'react'
import { Box, Text, useApp, useInput } from 'ink'
import TextInput from 'ink-text-input'
import { CommandDispatcher } from '../commands/dispatcher.js'
import { registry, initializeCommands } from '../commands/index.js'
import { InputHistory } from '../terminal/ansi.js'
import { parseSlashCommand, isSlashCommand } from '../utils/slashCommand.js'
import { 
  hasStoredApiKey, 
  getDefaultProvider, 
  saveApiKey,
  getConfiguredProviders 
} from '../storage/config.js'
import { validateApiKey } from '../utils/validation.js'
import type { ProviderID } from '../types/provider.js'
import type { Message } from '../types/message.js'
import type { Command, CommandState, LocalCommandResult } from '../commands/types.js'

const App: React.FC = () => {
  // State
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [isRunning, setIsRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [commandState, setCommandState] = useState<CommandState>({ isActive: false })
  const [provider, setProvider] = useState<ProviderID | null>(null)
  const [model, setModel] = useState('claude-sonnet-4-20250514')
  
  const { exit } = useApp()
  const historyRef = useRef(new InputHistory(100))
  const dispatcherRef = useRef<CommandDispatcher | null>(null)
  
  // Create dispatcher context
  const createDispatchContext = useCallback(() => ({
    setMessages,
    setCommandState,
    setInput,
    clearInput: () => setInput(''),
    
    getCurrentProvider: () => provider ?? 'anthropic',
    setProvider: (p: ProviderID, apiKey: string) => {
      setProvider(p)
      // Initialize provider adapter
    },
    switchProvider: (p: ProviderID, m?: string) => {
      setProvider(p)
      if (m) setModel(m)
    },
    hasProvider: () => provider !== null || 
      !!(process.env.ANTHROPIC_API_KEY || process.env.OPENAI_API_KEY || 
         process.env.GOOGLE_API_KEY || process.env.DEEPSEEK_API_KEY),
    
    runAgent: async (message: string) => {
      if (commandState.cancelRef?.cancelled) return
      setIsRunning(true)
      setError(null)
      try {
        // AgentLoop execution...
      } finally {
        setIsRunning(false)
      }
    },
    
    exit
  }), [provider, exit, commandState.cancelRef])
  
  // Handle input submission
  const handleSubmit = useCallback(async (inputValue?: string) => {
    const value = (inputValue ?? input).trim()
    if (!value || isRunning || commandState.isActive) return
    
    // Ensure dispatcher is initialized
    if (!dispatcherRef.current) {
      console.error('Dispatcher not initialized')
      return
    }
    
    // Add to history
    historyRef.current.add(value)
    
    // Parse input
    const slashCmd = parseSlashCommand(value)
    
    if (slashCmd) {
      // Add user message showing command
      setMessages(prev => [...prev, {
        role: 'user',
        content: value
      }])
      
      setInput('')
      
      // Dispatch command
      if (dispatcherRef.current) {
        const result = await dispatcherRef.current.dispatchSlashCommand(
          slashCmd.name, 
          slashCmd.args
        )
        
        if (result.error) {
          setError(result.error)
          setMessages(prev => [...prev, {
            role: 'system',
            content: result.error!,
            metadata: { isError: true }
          }])
        }
        
        if (result.jsx) {
          setCommandState({
            isActive: true,
            command: result.command,
            args: slashCmd.args,
            jsx: result.jsx,
            cancelRef: { cancelled: false }
          })
        }
      }
    } else {
      // Regular message
      if (!provider && 
          !process.env.ANTHROPIC_API_KEY && 
          !process.env.OPENAI_API_KEY && 
          !process.env.GOOGLE_API_KEY && 
          !process.env.DEEPSEEK_API_KEY) {
        setError('No provider configured. Use /login first.')
        return
      }
      
      setMessages(prev => [...prev, {
        role: 'user',
        content: value
      }])
      
      setInput('')
      setIsRunning(true)
      
      try {
        // Run agent loop...
      } finally {
        setIsRunning(false)
      }
    }
  }, [input, isRunning, commandState.isActive, provider])
  
  // Initialize dispatcher and commands
  useEffect(() => {
    initializeCommands()
    dispatcherRef.current = new CommandDispatcher(registry, createDispatchContext())
    
    // Check for initial setup (use IIFE to handle async)
    ;(async () => {
      const configuredProviders = await getConfiguredProviders()
      const hasEnvKey = process.env.ANTHROPIC_API_KEY || 
                        process.env.OPENAI_API_KEY || 
                        process.env.GOOGLE_API_KEY || 
                        process.env.DEEPSEEK_API_KEY
      
      if (configuredProviders.length === 0 && !hasEnvKey) {
        setMessages([{
          role: 'system',
          content: 'Welcome to AgentLoop! To get started, authenticate with an AI provider.'
        }])
        // Auto-trigger login command
        await handleSubmit('/login')
      } else {
        const defaultProvider = await getDefaultProvider()
        if (defaultProvider) {
          setProvider(defaultProvider)
        }
      }
    })()
  }, [handleSubmit])
  
  // Handle keyboard input
  useInput((inputKey, key) => {
    // ESC cancels active command OR exits
    if (key.escape) {
      if (commandState.isActive) {
        // Cancel the command
        if (commandState.cancelRef) {
          commandState.cancelRef.cancelled = true
        }
        setCommandState({ isActive: false })
        setMessages(prev => [...prev, {
          role: 'system',
          content: 'Command cancelled.'
        }])
        return
      }
      // No active command - exit
      exit()
    }
    
    // Ctrl+C always exits (even during agent run)
    if (key.ctrl && inputKey === 'c') {
      exit()
    }
    
    // Arrow keys for history navigation (only when not running or in command)
    if (!isRunning && !commandState.isActive) {
      if (key.upArrow) {
        const historyItem = historyRef.current.navigate('up')
        if (historyItem !== null) {
          setInput(historyItem)
        }
      }
      if (key.downArrow) {
        const historyItem = historyRef.current.navigate('down')
        if (historyItem !== null) {
          setInput(historyItem)
        }
      }
    }
  }, { isActive: true })  // Always active to handle ESC, Ctrl+C, and arrows
  
  // Clear error after delay
  useEffect(() => {
    if (error) {
      const timer = setTimeout(() => setError(null), 5000)
      return () => clearTimeout(timer)
    }
  }, [error])
  
  return (
    <Box flexDirection="column" padding={1} height="100%">
      {/* Header */}
      <Box marginBottom={1}>
        <Text bold color="cyan">AgentLoop CLI</Text>
        {provider && (
          <>
            <Text dimColor> | Provider: </Text>
            <Text color="yellow">{provider}</Text>
            <Text dimColor> | Model: </Text>
            <Text color="yellow">{model}</Text>
          </>
        )}
      </Box>
      
      {/* Messages */}
      <Box flexDirection="column" flexGrow={1} marginBottom={1}>
        {messages.length === 0 && (
          <Text dimColor>
            Type your message or use commands: /login, /help, /provider, /model
          </Text>
        )}
        
        {messages.map((msg, i) => (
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
      
      {/* Active command JSX (inline rendering) */}
      {commandState.isActive && commandState.jsx && (
        <Box marginBottom={1} borderStyle="round" borderColor="cyan" paddingX={1}>
          {commandState.jsx}
        </Box>
      )}
      
      {/* Status */}
      {isRunning && (
        <Box marginBottom={1}>
          <Text color="yellow">●</Text>
          <Text dimColor> Thinking...</Text>
        </Box>
      )}
      
      {error && (
        <Box marginBottom={1}>
          <Text color="red">Error: {error}</Text>
        </Box>
      )}
      
      {/* Input - only show when not running and no active command */}
      {!isRunning && !commandState.isActive && (
        <Box>
          <Text bold color="green">{'>'} </Text>
          <TextInput
            value={input}
            onChange={setInput}
            onSubmit={() => handleSubmit()}
          />
        </Box>
      )}
      
      {/* Hint for canceling */}
      {commandState.isActive && (
        <Box>
          <Text dimColor>Press ESC to cancel</Text>
        </Box>
      )}
    </Box>
  )
}

export default App
```

**Key Fixes Applied:**

1. **TerminalManager Conflict (Problem 1)**: Removed raw mode input handling. All input goes through Ink's `useInput` and `TextInput`.

2. **React Anti-pattern (Problem 5)**: No `for await` loops in useEffect. All async operations are callback-based with proper cleanup.

3. **ESC Cancel Mechanism (Problem 6)**: Added `cancelRef` to track cancellation state. ESC key cancels active command and clears state.

4. **checkInitialSetup Empty Array (Problem 9)**: Changed from `Promise.any()` to `getConfiguredProviders()` which returns an array (empty if none).

5. **Command State Cleanup**: When command completes or is cancelled, `setCommandState({ isActive: false })` properly clears the state.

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
LoginWizard validates, saves to config file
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
hasProvider() → false
    ↓
Show error: "No provider configured. Use /login first."
```

### 3. First Launch (No Credentials)

```
App mounts
    ↓
checkInitialSetup()
    ↓
getConfiguredProviders() → [] (empty array)
    ↓
No env vars set
    ↓
Add welcome system message
    ↓
Auto-trigger handleSubmit('/login')
    ↓
LoginWizard renders inline
```

### 4. User Cancels Command with ESC

```
User presses ESC
    ↓
useInput handler catches key.escape
    ↓
Check commandState.isActive → true
    ↓
Set cancelRef.current.cancelled = true
    ↓
setCommandState({ isActive: false })
    ↓
Command UI removed, "Command cancelled" message shown
```

## File Structure

```
src/
├── terminal/                    # I/O Layer (utilities only, no input handling)
│   └── ansi.ts                 # ANSI escape sequences & InputHistory class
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
├── storage/                     # Storage Layer
│   ├── config.ts               # Config file management (API keys, settings)
│   └── session.ts              # Session/conversation persistence
├── utils/                       # Shared Utilities
│   ├── slashCommand.ts         # Slash command parser
│   ├── validation.ts           # API key validation
│   └── logger.ts               # Logging utilities
├── types/                       # Type Definitions
│   ├── provider.ts             # ProviderID type
│   └── message.ts              # Message types
└── components/                  # Application Layer - UI
    └── App.tsx                 # Main app (Ink-based, uses useInput)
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

---

## Core UI Components

### 1. Message Rendering System

#### Message Types (`src/types/message.ts`)

```typescript
export type MessageRole = 'user' | 'assistant' | 'system' | 'tool'

// Content block types from Anthropic SDK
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

// Message types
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

#### Message Component (`src/components/Message.tsx`)

```typescript
import React from 'react'
import { Box, Text } from 'ink'
import type { Message } from '../types/message.js'
import { UserMessage } from './messages/UserMessage.js'
import { AssistantMessage } from './messages/AssistantMessage.js'
import { SystemMessage } from './messages/SystemMessage.js'
import { ToolMessage } from './messages/ToolMessage.js'

interface MessageProps {
  message: Message
  verbose?: boolean
}

export function Message({ message, verbose = false }: MessageProps) {
  switch (message.role) {
    case 'user':
      return <UserMessage message={message} />
    case 'assistant':
      return <AssistantMessage message={message} verbose={verbose} />
    case 'system':
      return <SystemMessage message={message} />
    case 'tool':
      return <ToolMessage message={message} />
    default:
      return null
  }
}
```

#### AssistantMessage (`src/components/messages/AssistantMessage.tsx`)

```typescript
import React, { useState } from 'react'
import { Box, Text } from 'ink'
import type { AssistantMessage as AssistantMessageType, ContentBlock } from '../../types/message.js'
import { TextBlock } from './blocks/TextBlock.js'
import { ThinkingBlock } from './blocks/ThinkingBlock.js'
import { ToolUseBlock } from './blocks/ToolUseBlock.js'

interface Props {
  message: AssistantMessageType
  verbose?: boolean
}

export function AssistantMessage({ message, verbose = false }: Props) {
  const [expandedThinking, setExpandedThinking] = useState(false)
  
  return (
    <Box flexDirection="column" marginBottom={1}>
      <Box>
        <Text bold color="blue">Assistant</Text>
        {message.model && <Text dimColor> ({message.model})</Text>}
      </Box>
      
      <Box flexDirection="column" marginLeft={2}>
        {Array.isArray(message.content) ? (
          message.content.map((block, index) => (
            <ContentBlockRenderer 
              key={index}
              block={block}
              verbose={verbose}
              expandedThinking={expandedThinking}
              onToggleThinking={() => setExpandedThinking(!expandedThinking)}
            />
          ))
        ) : (
          <Text>{message.content}</Text>
        )}
      </Box>
    </Box>
  )
}

function ContentBlockRenderer({ 
  block, 
  verbose, 
  expandedThinking, 
  onToggleThinking 
}: { 
  block: ContentBlock
  verbose: boolean
  expandedThinking: boolean
  onToggleThinking: () => void
}) {
  switch (block.type) {
    case 'text':
      return <TextBlock block={block} />
    case 'thinking':
      return <ThinkingBlock block={block} expanded={expandedThinking} onToggle={onToggleThinking} />
    case 'tool_use':
      return <ToolUseBlock block={block} verbose={verbose} />
    case 'tool_result':
      return null // Handled separately
    default:
      return null
  }
}
```

#### ThinkingBlock (`src/components/messages/blocks/ThinkingBlock.tsx`)

```typescript
import React from 'react'
import { Box, Text } from 'ink'
import type { ThinkingBlock as ThinkingBlockType } from '../../../types/message.js'

interface Props {
  block: ThinkingBlockType
  expanded: boolean
  onToggle: () => void
}

export function ThinkingBlock({ block, expanded, onToggle }: Props) {
  const preview = block.thinking.slice(0, 100)
  const hasMore = block.thinking.length > 100
  
  if (!expanded) {
    return (
      <Box marginLeft={1} marginBottom={1}>
        <Text dimColor color="gray">
          💭 {preview}{hasMore ? '...' : ''}
          {hasMore && <Text color="cyan"> [Click to expand]</Text>}
        </Text>
      </Box>
    )
  }
  
  return (
    <Box flexDirection="column" marginLeft={1} marginBottom={1}>
      <Box>
        <Text dimColor color="gray">💭 Thinking:</Text>
        <Text dimColor color="cyan" onPress={onToggle}> [collapse]</Text>
      </Box>
      <Box marginLeft={2}>
        <Text dimColor color="gray">{block.thinking}</Text>
      </Box>
    </Box>
  )
}
```

#### ToolUseBlock (`src/components/messages/blocks/ToolUseBlock.tsx`)

```typescript
import React, { useState } from 'react'
import { Box, Text } from 'ink'
import type { ToolUseBlock as ToolUseBlockType } from '../../../types/message.js'

interface Props {
  block: ToolUseBlockType
  verbose: boolean
}

export function ToolUseBlock({ block, verbose }: Props) {
  const [expanded, setExpanded] = useState(verbose)
  
  // Format input for display
  const inputStr = JSON.stringify(block.input, null, 2)
  const inputPreview = inputStr.slice(0, 200)
  const hasMore = inputStr.length > 200
  
  // Tool name color mapping
  const toolColors: Record<string, string> = {
    file_read: 'green',
    file_write: 'yellow',
    file_edit: 'yellow',
    edit: 'yellow',
    bash: 'magenta',
    glob: 'cyan',
    grep: 'blue',
    agent: 'magenta',
  }
  
  const color = toolColors[block.name] || 'white'
  
  return (
    <Box flexDirection="column" marginLeft={1} marginBottom={1}>
      <Box>
        <Text color={color} bold>▸ {block.name}</Text>
        {!expanded && <Text dimColor> {inputPreview}{hasMore ? '...' : ''}</Text>}
        {hasMore && (
          <Text dimColor color="cyan" onPress={() => setExpanded(!expanded)}>
            {expanded ? ' [less]' : ' [more]'}
          </Text>
        )}
      </Box>
      
      {expanded && (
        <Box marginLeft={2} marginTop={1}>
          <Text dimColor>{inputStr}</Text>
        </Box>
      )}
    </Box>
  )
}
```

### 2. Status Line (`src/components/StatusLine.tsx`)

Displays model, token usage, cost, and context window information.

```typescript
import React from 'react'
import { Box, Text } from 'ink'
import type { ProviderID } from '../types/provider.js'

interface StatusLineProps {
  provider: ProviderID
  model: string
  tokens: {
    input: number
    output: number
    total: number
    limit: number
  }
  cost: {
    total: number
    session: number
  }
  isRunning: boolean
}

export function StatusLine({ provider, model, tokens, cost, isRunning }: StatusLineProps) {
  const contextPercent = Math.round((tokens.total / tokens.limit) * 100)
  const contextColor = contextPercent > 90 ? 'red' : contextPercent > 70 ? 'yellow' : 'green'
  
  return (
    <Box flexDirection="column" borderStyle="single" borderColor="gray" paddingX={1}>
      {/* Top row: Model and status */}
      <Box justifyContent="space-between">
        <Box>
          <Text bold color="cyan">{provider}</Text>
          <Text dimColor> | </Text>
          <Text>{model}</Text>
        </Box>
        <Box>
          {isRunning && (
            <>
              <Text color="yellow">● </Text>
              <Text dimColor>Thinking...</Text>
            </>
          )}
        </Box>
      </Box>
      
      {/* Bottom row: Usage stats */}
      <Box justifyContent="space-between">
        <Box>
          <Text dimColor>Tokens: </Text>
          <Text>{tokens.input.toLocaleString()} in</Text>
          <Text dimColor> / </Text>
          <Text>{tokens.output.toLocaleString()} out</Text>
        </Box>
        
        <Box>
          <Text dimColor>Context: </Text>
          <Text color={contextColor}>{contextPercent}%</Text>
          <Text dimColor> used</Text>
        </Box>
        
        {cost.session > 0 && (
          <Box>
            <Text dimColor>Cost: </Text>
            <Text color="green">${cost.session.toFixed(4)}</Text>
          </Box>
        )}
      </Box>
      
      {/* Context bar */}
      <Box marginTop={1}>
        <Text dimColor>[</Text>
        <Box width={50}>
          <Text color={contextColor} bold>
            {'█'.repeat(Math.floor(contextPercent / 2))}
          </Text>
          <Text dimColor>{'░'.repeat(50 - Math.floor(contextPercent / 2))}</Text>
        </Box>
        <Text dimColor>]</Text>
      </Box>
    </Box>
  )
}
```

### 3. Tool Execution Display

#### ToolMessage (`src/components/messages/ToolMessage.tsx`)

```typescript
import React from 'react'
import { Box, Text } from 'ink'
import type { ToolMessage as ToolMessageType } from '../../types/message.js'

interface Props {
  message: ToolMessageType
}

export function ToolMessage({ message }: Props) {
  const isError = message.isError
  const color = isError ? 'red' : 'green'
  const icon = isError ? '✗' : '✓'
  
  // Truncate long output
  const maxLength = 500
  const content = message.content.length > maxLength
    ? message.content.slice(0, maxLength) + '\n... (truncated)'
    : message.content
  
  return (
    <Box flexDirection="column" marginLeft={4} marginBottom={1}>
      <Box>
        <Text color={color} bold>{icon} {message.toolName}</Text>
        <Text dimColor> result</Text>
      </Box>
      
      <Box marginLeft={2}>
        <Text dimColor color={isError ? 'red' : 'white'}>
          {content}
        </Text>
      </Box>
    </Box>
  )
}
```

#### Tool Progress Indicator (`src/components/ToolProgress.tsx`)

Shows real-time tool execution status.

```typescript
import React from 'react'
import { Box, Text } from 'ink'

interface ToolProgressProps {
  toolName: string
  status: 'pending' | 'running' | 'done' | 'error'
  duration?: number
}

export function ToolProgress({ toolName, status, duration }: ToolProgressProps) {
  const statusConfig = {
    pending: { icon: '○', color: 'gray' },
    running: { icon: '◉', color: 'yellow' },
    done: { icon: '●', color: 'green' },
    error: { icon: '●', color: 'red' },
  }
  
  const { icon, color } = statusConfig[status]
  
  return (
    <Box>
      <Text color={color}>{icon}</Text>
      <Text> {toolName}</Text>
      {duration && <Text dimColor> ({duration}ms)</Text>}
    </Box>
  )
}
```

### 4. SearchBox Component (`src/components/SearchBox.tsx`)

A reusable component for navigating and selecting from a list of items. Used in `/resume`, `/history`, `/model`, `/provider` commands.

```typescript
import React, { useState, useEffect } from 'react'
import { Box, Text, useInput } from 'ink'

export interface SearchBoxProps<T> {
  items: T[]
  title: string
  renderItem: (item: T, isSelected: boolean, index: number) => React.ReactNode
  getItemKey: (item: T) => string
  onSelect: (item: T) => void
  onCancel?: () => void
  emptyMessage?: string
  loading?: boolean
  loadingMessage?: string
}

export function SearchBox<T>({
  items,
  title,
  renderItem,
  getItemKey,
  onSelect,
  onCancel,
  emptyMessage = 'No items found',
  loading = false,
  loadingMessage = 'Loading...',
}: SearchBoxProps<T>) {
  const [selectedIndex, setSelectedIndex] = useState(0)
  
  // Reset selection when items change
  useEffect(() => {
    setSelectedIndex(0)
  }, [items])
  
  // Keyboard navigation
  useInput(
    (input, key) => {
      if (key.upArrow) {
        setSelectedIndex((prev) => Math.max(0, prev - 1))
      }
      
      if (key.downArrow) {
        setSelectedIndex((prev) => Math.min(items.length - 1, prev + 1))
      }
      
      if (key.return && items[selectedIndex]) {
        onSelect(items[selectedIndex]!)
      }
      
      if (key.escape) {
        onCancel?.()
      }
    },
    { isActive: !loading && items.length > 0 }
  )
  
  // Loading state
  if (loading) {
    return (
      <Box flexDirection="column">
        <Text dimColor>{loadingMessage}</Text>
      </Box>
    )
  }
  
  // Empty state
  if (items.length === 0) {
    return (
      <Box flexDirection="column">
        <Text dimColor>{emptyMessage}</Text>
      </Box>
    )
  }
  
  return (
    <Box flexDirection="column">
      {/* Title */}
      <Text bold color="cyan">{title}</Text>
      <Text dimColor> ↑↓ Navigate | Enter Select{onCancel ? ' | Esc Cancel' : ''}</Text>
      <Text> </Text>
      
      {/* Items list */}
      {items.map((item, index) => (
        <Box key={getItemKey(item)}>
          {renderItem(item, index === selectedIndex, index)}
        </Box>
      ))}
    </Box>
  )
}
```

#### Usage Examples

**Session Selection (in /resume):**

```typescript
import { SearchBox } from '../components/SearchBox.js'
import type { SessionMeta } from '../storage/session.js'

function ResumeWizard({ onDone, context }) {
  const [sessions, setSessions] = useState<SessionMeta[]>([])
  const [loading, setLoading] = useState(true)
  
  useEffect(() => {
    listSessions().then(list => {
      setSessions(list)
      setLoading(false)
    })
  }, [])
  
  return (
    <SearchBox
      items={sessions}
      title="Select a session to resume:"
      getItemKey={(s) => s.id}
      renderItem={(session, isSelected) => (
        <Box marginLeft={1}>
          <Text color={isSelected ? 'cyan' : undefined}>
            {isSelected ? '▸ ' : '  '}
          </Text>
          <Box flexDirection="column">
            <Text bold={isSelected} color={isSelected ? 'white' : 'gray'}>
              {session.title || 'Untitled session'}
            </Text>
            <Text dimColor>
              {formatDate(session.updatedAt)} · {session.messageCount} messages · {session.provider}
            </Text>
          </Box>
        </Box>
      )}
      onSelect={(session) => {
        // Load and restore session
        handleResume(session.id)
      }}
      onCancel={() => onDone('Resume cancelled')}
      loading={loading}
    />
  )
}
```

**Model Selection (in /model):**

```typescript
import { SearchBox } from '../components/SearchBox.js'

const MODELS = {
  anthropic: [
    { id: 'claude-sonnet-4-20250514', name: 'Claude Sonnet 4' },
    { id: 'claude-3-5-sonnet-20241022', name: 'Claude 3.5 Sonnet' },
    { id: 'claude-3-haiku-20240307', name: 'Claude 3 Haiku' },
  ],
  openai: [
    { id: 'gpt-4o', name: 'GPT-4o' },
    { id: 'gpt-4o-mini', name: 'GPT-4o Mini' },
    { id: 'o1-preview', name: 'O1 Preview' },
  ],
}

function ModelPicker({ provider, onSelect, onCancel }) {
  const models = MODELS[provider] || []
  
  return (
    <SearchBox
      items={models}
      title="Select a model:"
      getItemKey={(m) => m.id}
      renderItem={(model, isSelected) => (
        <Box marginLeft={1}>
          <Text color={isSelected ? 'cyan' : undefined}>
            {isSelected ? '▸ ' : '  '}
          </Text>
          <Text bold={isSelected}>{model.name}</Text>
          <Text dimColor> ({model.id})</Text>
        </Box>
      )}
      onSelect={(model) => onSelect(model.id)}
      onCancel={onCancel}
    />
  )
}
```

**Provider Selection (in /provider):**

```typescript
import { SearchBox } from '../components/SearchBox.js'
import { getConfiguredProviders } from '../storage/config.js'

const PROVIDER_INFO = {
  anthropic: { name: 'Anthropic', defaultModel: 'claude-sonnet-4-20250514' },
  openai: { name: 'OpenAI', defaultModel: 'gpt-4o' },
  google: { name: 'Google AI', defaultModel: 'gemini-2.0-flash' },
  deepseek: { name: 'DeepSeek', defaultModel: 'deepseek-chat' },
}

function ProviderPicker({ onSelect, onCancel }) {
  const [configured, setConfigured] = useState<ProviderID[]>([])
  const providers = Object.keys(PROVIDER_INFO) as ProviderID[]
  
  return (
    <SearchBox
      items={providers}
      title="Select a provider:"
      getItemKey={(p) => p}
      renderItem={(provider, isSelected) => (
        <Box marginLeft={1}>
          <Text color={isSelected ? 'cyan' : undefined}>
            {isSelected ? '▸ ' : '  '}
          </Text>
          <Text bold={isSelected}>{PROVIDER_INFO[provider].name}</Text>
          {configured.includes(provider) && (
            <Text color="green"> ✓ configured</Text>
          )}
        </Box>
      )}
      onSelect={(provider) => onSelect(provider)}
      onCancel={onCancel}
    />
  )
}
```

### 5. File Structure Update

```
src/
├── components/
│   ├── App.tsx                    # Main app
│   ├── StatusLine.tsx             # Status bar
│   ├── ToolProgress.tsx           # Tool execution indicator
│   ├── SearchBox.tsx              # Reusable search/select component
│   ├── Message.tsx                # Message router
│   ├── messages/
│   │   ├── UserMessage.tsx        # User message display
│   │   ├── AssistantMessage.tsx   # Assistant message with blocks
│   │   ├── SystemMessage.tsx      # System/error messages
│   │   ├── ToolMessage.tsx        # Tool result display
│   │   └── blocks/
│   │       ├── TextBlock.tsx      # Text content
│   │       ├── ThinkingBlock.tsx  # Thinking/reasoning
│   │       └── ToolUseBlock.tsx   # Tool invocation
│   └── index.ts                   # Exports
├── types/
│   ├── message.ts                 # Message types (expanded)
│   ├── provider.ts
│   └── tool.ts
```

### 6. Key Features

**Message Rendering:**
- Supports all content block types (text, thinking, tool_use, tool_result)
- Collapsible thinking blocks
- Expandable tool inputs
- Color-coded tool names
- Error highlighting

**Status Line:**
- Model and provider display
- Token usage (input/output/total)
- Context window percentage with visual bar
- Session cost tracking
- Running indicator

**Tool Execution:**
- Progress indicators (pending/running/done/error)
- Result truncation for long outputs
- Error differentiation
- Duration tracking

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
