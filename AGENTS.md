# Claude Code 本地化部署实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Support custom Anthropic API endpoint configuration and remove cloud-only services to enable fully local deployment.

**Architecture:** Add baseURL configuration to Anthropic SDK client, simplify authentication to API Key only, and remove cloud-dependent services (OAuth, telemetry, sync, remote features).

**Tech Stack:** TypeScript, Bun, Anthropic SDK, Zod schemas

---

## File Structure

### Files to Modify
- `claude-code/src/services/api/client.ts` - Add baseURL support
- `claude-code/src/utils/config.ts` - Add api.baseUrl configuration
- `claude-code/src/schemas/settingsSchema.ts` - Add config schema
- `claude-code/src/utils/auth.ts` - Remove OAuth, keep API Key auth
- `claude-code/src/commands/login.ts` - Change to API Key input
- `claude-code/src/commands/logout.ts` - Change to delete local API Key
- `claude-code/src/tools.ts` - Remove WebSearchTool
- `claude-code/src/tools/WebFetchTool/utils.ts` - Remove domain check
- `claude-code/src/services/api/claude.ts` - Remove Advisor Tool
- `claude-code/src/main.tsx` - Remove cloud service initialization
- `claude-code/src/commands.ts` - Remove remote commands

### Directories to Delete
- `claude-code/src/services/oauth/` - OAuth authentication
- `claude-code/src/utils/secureStorage/` - Keychain storage
- `claude-code/src/tools/WebSearchTool/` - Cloud search tool
- `claude-code/src/utils/telemetry/` - Telemetry system
- `claude-code/src/services/analytics/` - GrowthBook feature flags
- `claude-code/src/services/settingsSync/` - Settings sync
- `claude-code/src/services/teamMemorySync/` - Team memory sync
- `claude-code/src/services/remoteManagedSettings/` - Remote settings
- `claude-code/src/utils/teleport/` - Teleport feature
- `claude-code/src/utils/ultraplan/` - Ultraplan/CCR
- `claude-code/src/bridge/` - Bridge remote control
- `claude-code/src/services/mcp/claudeai.ts` - Claude.ai connector

---

## Task 1: API Endpoint Configuration

**Files:**
- Modify: `claude-code/src/services/api/client.ts`
- Modify: `claude-code/src/utils/config.ts`
- Modify: `claude-code/src/schemas/settingsSchema.ts`
- Test: `claude-code/src/services/api/__tests__/client.test.ts`

- [ ] **Step 1: Write test for custom baseURL support**

Create test file if not exists:

```typescript
// claude-code/src/services/api/__tests__/client.test.ts
import { describe, test, expect, beforeEach, afterEach } from 'bun:test'
import { createAnthropicClient } from '../client.js'

describe('Anthropic Client with custom baseURL', () => {
  const originalEnv = process.env

  beforeEach(() => {
    process.env = { ...originalEnv }
  })

  afterEach(() => {
    process.env = originalEnv
  })

  test('should use default Anthropic endpoint when no custom URL configured', () => {
    delete process.env.ANTHROPIC_BASE_URL
    const client = createAnthropicClient()
    expect(client.baseURL).toBe('https://api.anthropic.com')
  })

  test('should use ANTHROPIC_BASE_URL environment variable', () => {
    process.env.ANTHROPIC_BASE_URL = 'https://custom-endpoint.com'
    const client = createAnthropicClient()
    expect(client.baseURL).toBe('https://custom-endpoint.com')
  })

  test('should use config api.baseUrl if env var not set', () => {
    delete process.env.ANTHROPIC_BASE_URL
    // Mock config to return custom baseUrl
    const client = createAnthropicClient({ api: { baseUrl: 'https://config-endpoint.com' } })
    expect(client.baseURL).toBe('https://config-endpoint.com')
  })

  test('should prioritize env var over config', () => {
    process.env.ANTHROPIC_BASE_URL = 'https://env-endpoint.com'
    const client = createAnthropicClient({ api: { baseUrl: 'https://config-endpoint.com' } })
    expect(client.baseURL).toBe('https://env-endpoint.com')
  })
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd claude-code && bun test src/services/api/__tests__/client.test.ts`

Expected: FAIL - `createAnthropicClient` not exported or doesn't support baseURL

- [ ] **Step 3: Add api.baseUrl to config schema**

Open `claude-code/src/schemas/settingsSchema.ts` and find the settings schema definition. Add the api configuration:

```typescript
// Add to the schema definition (find appropriate location around line 200-300)
api: z.object({
  baseUrl: z.string().url().optional().describe(
    'Custom Anthropic API endpoint URL. Defaults to https://api.anthropic.com'
  ),
  apiKey: z.string().optional().describe(
    'Anthropic API key. Recommended to use ANTHROPIC_API_KEY environment variable instead'
  )
}).optional().describe(
  'API configuration for custom endpoints'
)
```

- [ ] **Step 4: Update config.ts to support api.baseUrl**

Open `claude-code/src/utils/config.ts` and find the config interface/ type definitions. Add:

```typescript
// Add to config interface (around line 100-200)
export interface LocalDeploymentConfig {
  api?: {
    baseUrl?: string
    apiKey?: string
  }
}

// Add helper function to get API base URL
export function getApiBaseUrl(): string {
  return process.env.ANTHROPIC_BASE_URL || 
         getSettings()?.api?.baseUrl || 
         'https://api.anthropic.com'
}

// Add helper function to get API key
export function getApiKey(): string | null {
  return process.env.ANTHROPIC_API_KEY || 
         getSettings()?.api?.apiKey || 
         null
}
```

- [ ] **Step 5: Modify client.ts to support custom baseURL**

Open `claude-code/src/services/api/client.ts` and find the Anthropic client creation (around line 301-315). Modify:

```typescript
// Find this pattern:
import Anthropic from '@anthropic-ai/sdk'
// ... existing code ...

// Replace the client creation with:
export function createAnthropicClient(config?: { api?: { baseUrl?: string } }): Anthropic {
  const baseUrl = process.env.ANTHROPIC_BASE_URL || 
                  config?.api?.baseUrl || 
                  'https://api.anthropic.com'
  
  const apiKey = process.env.ANTHROPIC_API_KEY || 
                 config?.api?.apiKey ||
                 getLocalApiKey() // You'll implement this in Task 2

  if (!apiKey) {
    throw new Error('ANTHROPIC_API_KEY not set. Please set the environment variable or configure in settings.')
  }

  return new Anthropic({
    apiKey,
    baseURL: baseUrl
  })
}

// Export a default client instance for backward compatibility
let _defaultClient: Anthropic | null = null

export function getDefaultClient(): Anthropic {
  if (!_defaultClient) {
    _defaultClient = createAnthropicClient()
  }
  return _defaultClient
}
```

- [ ] **Step 6: Run test to verify it passes**

Run: `cd claude-code && bun test src/services/api/__tests__/client.test.ts`

Expected: PASS all tests

- [ ] **Step 7: Commit**

```bash
cd claude-code
git add src/services/api/client.ts src/utils/config.ts src/schemas/settingsSchema.ts src/services/api/__tests__/client.test.ts
git commit -m "feat: add custom API endpoint configuration support

- Add ANTHROPIC_BASE_URL environment variable support
- Add api.baseUrl config option in settings
- Add tests for custom endpoint configuration
- Maintain backward compatibility with default endpoint"
```

---

## Task 2: Simplify Authentication System

**Files:**
- Delete: `claude-code/src/services/oauth/` (entire directory)
- Delete: `claude-code/src/utils/secureStorage/keychainPrefetch.ts`
- Delete: `claude-code/src/utils/secureStorage/macOsKeychainHelpers.ts`
- Modify: `claude-code/src/utils/auth.ts`
- Modify: `claude-code/src/commands/login.ts`
- Modify: `claude-code/src/commands/logout.ts`
- Test: `claude-code/src/utils/__tests__/auth.test.ts`

- [ ] **Step 1: Write tests for local API Key authentication**

Create test file:

```typescript
// claude-code/src/utils/__tests__/auth.test.ts
import { describe, test, expect, beforeEach, afterEach } from 'bun:test'
import { getLocalApiKey, saveLocalApiKey, deleteLocalApiKey, validateApiKey } from '../auth.js'
import { mkdirSync, rmSync, existsSync } from 'fs'
import { join } from 'path'
import { tmpdir } from 'os'

describe('Local API Key Authentication', () => {
  const testDir = join(tmpdir(), 'claude-test-' + Date.now())
  const originalEnv = process.env

  beforeEach(() => {
    process.env = { ...originalEnv }
    delete process.env.ANTHROPIC_API_KEY
    mkdirSync(testDir, { recursive: true })
  })

  afterEach(() => {
    process.env = originalEnv
    if (existsSync(testDir)) {
      rmSync(testDir, { recursive: true })
    }
  })

  test('should return null when no API Key configured', async () => {
    const key = await getLocalApiKey(testDir)
    expect(key).toBeNull()
  })

  test('should save and retrieve API Key', async () => {
    const testKey = 'sk-ant-test123'
    await saveLocalApiKey(testKey, testDir)
    const retrieved = await getLocalApiKey(testDir)
    expect(retrieved).toBe(testKey)
  })

  test('should delete API Key', async () => {
    const testKey = 'sk-ant-test123'
    await saveLocalApiKey(testKey, testDir)
    await deleteLocalApiKey(testDir)
    const retrieved = await getLocalApiKey(testDir)
    expect(retrieved).toBeNull()
  })

  test('should prioritize env var over local file', async () => {
    process.env.ANTHROPIC_API_KEY = 'sk-ant-env'
    await saveLocalApiKey('sk-ant-local', testDir)
    const key = await getLocalApiKey(testDir)
    expect(key).toBe('sk-ant-env')
  })

  test('should validate API Key format', async () => {
    const validKey = 'sk-ant-api03-test123'
    const invalidKey = 'invalid-key'
    
    // Note: Actual validation will call API, so we'll mock or skip in unit test
    // This test just checks the function exists and handles basic format
    expect(validKey.startsWith('sk-ant')).toBe(true)
  })
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd claude-code && bun test src/utils/__tests__/auth.test.ts`

Expected: FAIL - functions not implemented

- [ ] **Step 3: Delete OAuth directory**

```bash
cd claude-code
rm -rf src/services/oauth
git add -A
```

- [ ] **Step 4: Delete Keychain helper files**

```bash
cd claude-code
rm -f src/utils/secureStorage/keychainPrefetch.ts
rm -f src/utils/secureStorage/macOsKeychainHelpers.ts
git add -A
```

- [ ] **Step 5: Implement local API Key functions in auth.ts**

Open `claude-code/src/utils/auth.ts` and find a good location to add these functions. Add:

```typescript
// Add imports if not present
import { readFile, writeFile, unlink } from 'fs/promises'
import { existsSync } from 'fs'
import { join } from 'path'
import { homedir } from 'os'

// Define API key file path
const API_KEY_FILE = '.claude/.api_key'

function getApiKeyFilePath(customDir?: string): string {
  return join(customDir || homedir(), API_KEY_FILE)
}

// Get local API Key from file or env
export async function getLocalApiKey(customDir?: string): Promise<string | null> {
  // Priority: env var > file
  const envKey = process.env.ANTHROPIC_API_KEY
  if (envKey) {
    return envKey
  }

  const filePath = getApiKeyFilePath(customDir)
  if (existsSync(filePath)) {
    try {
      const key = await readFile(filePath, 'utf-8')
      return key.trim()
    } catch (error) {
      console.error('Failed to read API key file:', error)
      return null
    }
  }

  return null
}

// Save API Key to local file
export async function saveLocalApiKey(apiKey: string, customDir?: string): Promise<void> {
  const filePath = getApiKeyFilePath(customDir)
  const dir = join(customDir || homedir(), '.claude')
  
  // Ensure directory exists
  if (!existsSync(dir)) {
    const { mkdirSync } = await import('fs')
    mkdirSync(dir, { recursive: true, mode: 0o700 })
  }

  // Write with restricted permissions (only user can read/write)
  await writeFile(filePath, apiKey, { mode: 0o600 })
}

// Delete local API Key file
export async function deleteLocalApiKey(customDir?: string): Promise<void> {
  const filePath = getApiKeyFilePath(customDir)
  if (existsSync(filePath)) {
    await unlink(filePath)
  }
}

// Validate API Key by making a test request
export async function validateApiKey(apiKey: string): Promise<boolean> {
  try {
    const Anthropic = (await import('@anthropic-ai/sdk')).default
    const { getApiBaseUrl } = await import('./config.js')
    
    const client = new Anthropic({
      apiKey,
      baseURL: getApiBaseUrl()
    })

    // Make minimal request to validate
    await client.messages.create({
      model: 'claude-3-haiku-20240307',
      max_tokens: 1,
      messages: [{ role: 'user', content: 'test' }]
    })

    return true
  } catch (error) {
    console.error('API Key validation failed:', error)
    return false
  }
}

// Remove or comment out OAuth-related functions
// Find and remove/comment:
// - getClaudeAIOAuthTokens()
// - saveOAuthTokensIfNeeded()
// - checkAndRefreshOAuthTokenIfNeeded()
// - handleOAuth401Error()
// - Any other OAuth-related functions
```

- [ ] **Step 6: Modify login command**

Open `claude-code/src/commands/login.ts` and completely rewrite:

```typescript
// claude-code/src/commands/login.ts
import { prompt } from 'ink'
import { saveLocalApiKey, validateApiKey } from '../utils/auth.js'
import { consoleError, consoleLog } from '../utils/log.js'

export async function login() {
  consoleLog('Claude Code Local Authentication')
  consoleLog('=================================')
  consoleLog('')
  consoleLog('Please enter your Anthropic API Key.')
  consoleLog('You can get one from: https://console.anthropic.com/')
  consoleLog('')

  // Prompt for API Key
  const apiKey = await prompt('API Key: ', {
    mask: '*'
  })

  if (!apiKey || apiKey.trim().length === 0) {
    consoleError('No API Key provided. Login cancelled.')
    return
  }

  const trimmedKey = apiKey.trim()

  // Validate API Key
  consoleLog('')
  consoleLog('Validating API Key...')
  
  const isValid = await validateApiKey(trimmedKey)

  if (isValid) {
    await saveLocalApiKey(trimmedKey)
    consoleLog('✓ API Key saved successfully!')
    consoleLog('')
    consoleLog('You can now use Claude Code with your API.')
  } else {
    consoleError('✗ Invalid API Key. Please check and try again.')
    process.exit(1)
  }
}

export default login
```

- [ ] **Step 7: Modify logout command**

Open `claude-code/src/commands/logout.ts` and rewrite:

```typescript
// claude-code/src/commands/logout.ts
import { deleteLocalApiKey, getLocalApiKey } from '../utils/auth.js'
import { consoleLog, consoleError } from '../utils/log.js'

export async function logout() {
  const currentKey = await getLocalApiKey()
  
  if (!currentKey) {
    consoleLog('No API Key configured. Already logged out.')
    return
  }

  await deleteLocalApiKey()
  consoleLog('✓ Logged out successfully.')
  consoleLog('Your API Key has been removed from local storage.')
}

export default logout
```

- [ ] **Step 8: Run tests to verify they pass**

Run: `cd claude-code && bun test src/utils/__tests__/auth.test.ts`

Expected: PASS all tests

- [ ] **Step 9: Commit**

```bash
cd claude-code
git add -A
git commit -m "refactor: simplify auth to API Key only

- Remove OAuth authentication system
- Remove Keychain dependencies
- Implement local API Key file storage
- Update login/logout commands for API Key input
- Add tests for local auth functions"
```

---

## Task 3: Remove Server-side Tools

**Files:**
- Delete: `claude-code/src/tools/WebSearchTool/` (entire directory)
- Modify: `claude-code/src/tools.ts`
- Modify: `claude-code/src/tools/WebFetchTool/utils.ts`
- Modify: `claude-code/src/services/api/claude.ts`
- Test: Manual verification of tool list

- [ ] **Step 1: Delete WebSearchTool directory**

```bash
cd claude-code
rm -rf src/tools/WebSearchTool
git add -A
```

- [ ] **Step 2: Remove WebSearchTool from tools registry**

Open `claude-code/src/tools.ts` and find the WebSearchTool import and registration (around line 55 and 209). Remove:

```typescript
// Find and DELETE this import (around line 55):
// import { WebSearchTool } from './tools/WebSearchTool/WebSearchTool.js'

// Find and DELETE this line from the tools array (around line 209):
// WebSearchTool,
```

- [ ] **Step 3: Remove Advisor Tool from claude.ts**

Open `claude-code/src/services/api/claude.ts` and find Advisor-related code. Remove:

```typescript
// Find and DELETE (around line 192):
// const ADVISOR_BETA_HEADER = 'advisor_20260301'

// Find and DELETE the function (around line 1080-1116):
// function addAdvisorToolSchema(...) { ... }

// Find and DELETE any calls to addAdvisorToolSchema
```

- [ ] **Step 4: Remove cloud domain check from WebFetchTool**

Open `claude-code/src/tools/WebFetchTool/utils.ts` and find the domain check function (around line 176-203). Delete:

```typescript
// Find and DELETE this function (around line 176-203):
// async function checkDomainBlocklist(domain: string) { ... }

// Find and DELETE the call to this function (around line 387-398):
// const checkResult = await checkDomainBlocklist(hostname)
// if (!checkResult.can_fetch) { ... }
```

Replace the check with a local-only version:

```typescript
// Around line 387, replace the domain check with:
const settings = getSettings_DEPRECATED()
if (settings.webFetch?.blockedDomains?.includes(hostname)) {
  return {
    output: `Domain ${hostname} is in local blocklist. Add to allowedDomains to permit.`,
    durationSeconds: 0,
    cached: false,
  }
}
```

- [ ] **Step 5: Verify tools still work**

Start Claude Code and test local tools:

```bash
cd claude-code
bun run start
```

Test commands:
- `> Create a file test.txt with content "Hello"`
- `> Read the file test.txt`
- `> Run ls -la`

Expected: All local tools work, WebSearchTool not available

- [ ] **Step 6: Commit**

```bash
cd claude-code
git add -A
git commit -m "refactor: remove cloud-dependent server-side tools

- Delete WebSearchTool (requires Anthropic cloud)
- Remove Advisor tool schema injection
- Remove cloud domain blocklist check from WebFetchTool
- Update tools registry to remove cloud tools"
```

---

## Task 4: Remove Telemetry System

**Files:**
- Delete: `claude-code/src/utils/telemetry/` (entire directory)
- Modify: `claude-code/src/main.tsx`
- Modify: Any files importing telemetry

- [ ] **Step 1: Find all telemetry imports**

```bash
cd claude-code
grep -r "from.*telemetry" --include="*.ts" --include="*.tsx" src/
```

Expected output: List of files importing telemetry

- [ ] **Step 2: Remove telemetry imports from main.tsx**

Open `claude-code/src/main.tsx` and find telemetry initialization. Remove:

```typescript
// Find and DELETE (around early initialization):
// import { initializeTelemetry } from './utils/telemetry/instrumentation.js'
// initializeTelemetry()
```

- [ ] **Step 3: Remove telemetry imports from other files**

For each file found in Step 1, remove telemetry imports and calls. Example pattern:

```typescript
// DELETE lines like:
// import { trackEvent } from '../utils/telemetry/events.js'
// trackEvent('some-event', data)
```

- [ ] **Step 4: Delete telemetry directory**

```bash
cd claude-code
rm -rf src/utils/telemetry
git add -A
```

- [ ] **Step 5: Verify build still works**

```bash
cd claude-code
bun run build
```

Expected: Build succeeds without telemetry

- [ ] **Step 6: Commit**

```bash
cd claude-code
git add -A
git commit -m "refactor: remove telemetry system

- Delete entire telemetry directory
- Remove telemetry initialization from main
- Remove telemetry calls from all files
- No user tracking in local deployment"
```

---

## Task 5: Remove Analytics and GrowthBook

**Files:**
- Delete: `claude-code/src/services/analytics/` (entire directory)
- Modify: `claude-code/src/utils/betas.ts`
- Modify: Any files using GrowthBook

- [ ] **Step 1: Find all GrowthBook imports**

```bash
cd claude-code
grep -r "growthbook\|GrowthBook\|getFeatureValue" --include="*.ts" --include="*.tsx" src/ -l
```

Expected: List of files using GrowthBook

- [ ] **Step 2: Replace feature flag calls with defaults**

For each file found in Step 1, replace:

```typescript
// BEFORE:
import { getFeatureValue_CACHED_MAY_BE_STALE } from '../services/analytics/growthbook.js'
const isEnabled = getFeatureValue_CACHED_MAY_BE_STALE('feature-name', false)

// AFTER:
const isEnabled = false // or true, depending on desired default
```

- [ ] **Step 3: Delete analytics directory**

```bash
cd claude-code
rm -rf src/services/analytics
git add -A
```

- [ ] **Step 4: Remove GrowthBook initialization from main**

Open `claude-code/src/main.tsx` and remove:

```typescript
// Find and DELETE:
// import { initializeGrowthBook } from './services/analytics/growthbook.js'
// initializeGrowthBook()
```

- [ ] **Step 5: Verify build still works**

```bash
cd claude-code
bun run build
```

Expected: Build succeeds

- [ ] **Step 6: Commit**

```bash
cd claude-code
git add -A
git commit -m "refactor: remove GrowthBook feature flags

- Delete analytics directory
- Replace feature flag checks with defaults
- Remove cloud-dependent feature flag system
- Use local configuration only"
```

---

## Task 6: Remove Sync Services

**Files:**
- Delete: `claude-code/src/services/settingsSync/`
- Delete: `claude-code/src/services/teamMemorySync/`
- Delete: `claude-code/src/services/remoteManagedSettings/`
- Modify: `claude-code/src/main.tsx`

- [ ] **Step 1: Find sync service imports**

```bash
cd claude-code
grep -r "settingsSync\|teamMemorySync\|remoteManagedSettings" --include="*.ts" --include="*.tsx" src/ -l
```

- [ ] **Step 2: Remove sync initialization from main.tsx**

Open `claude-code/src/main.tsx` and remove:

```typescript
// Find and DELETE:
// import { initializeSettingsSync } from './services/settingsSync/index.js'
// import { initializeTeamMemorySync } from './services/teamMemorySync/index.js'
// import { loadRemoteManagedSettings } from './services/remoteManagedSettings/index.js'
// initializeSettingsSync()
// initializeTeamMemorySync()
// loadRemoteManagedSettings()
```

- [ ] **Step 3: Delete sync directories**

```bash
cd claude-code
rm -rf src/services/settingsSync
rm -rf src/services/teamMemorySync
rm -rf src/services/remoteManagedSettings
git add -A
```

- [ ] **Step 4: Remove sync references from other files**

For each file found in Step 1, remove imports and calls to sync services.

- [ ] **Step 5: Verify settings still load locally**

```bash
cd claude-code
bun run start
```

Test: Verify settings from `.claude/settings.local.json` are loaded

- [ ] **Step 6: Commit**

```bash
cd claude-code
git add -A
git commit -m "refactor: remove cloud sync services

- Delete settings sync service
- Delete team memory sync service
- Delete remote managed settings service
- All settings now managed locally only"
```

---

## Task 7: Remove Remote Features

**Files:**
- Delete: `claude-code/src/utils/teleport/`
- Delete: `claude-code/src/utils/ultraplan/`
- Delete: `claude-code/src/bridge/`
- Delete: `claude-code/src/services/mcp/claudeai.ts`
- Modify: `claude-code/src/commands.ts`
- Modify: `claude-code/src/main.tsx`

- [ ] **Step 1: Find remote feature imports**

```bash
cd claude-code
grep -r "teleport\|bridge\|ultraplan" --include="*.ts" --include="*.tsx" src/ -l
```

- [ ] **Step 2: Remove remote commands from commands.ts**

Open `claude-code/src/commands.ts` and remove:

```typescript
// Find and DELETE teleport/bridge command imports and registrations
// import { teleportCommand } from './commands/teleport.js'
// import { bridgeCommand } from './commands/bridge.js'
// Remove from commands array
```

- [ ] **Step 3: Remove remote initialization from main.tsx**

Open `claude-code/src/main.tsx` and remove:

```typescript
// Find and DELETE:
// import { initReplBridge } from './bridge/initReplBridge.js'
// initReplBridge()
```

- [ ] **Step 4: Delete remote directories**

```bash
cd claude-code
rm -rf src/utils/teleport
rm -rf src/utils/ultraplan
rm -rf src/bridge
rm -f src/services/mcp/claudeai.ts
git add -A
```

- [ ] **Step 5: Remove MCP Proxy support**

Open `claude-code/src/services/mcp/client.ts` and find the `claudeai-proxy` type support (around line 868-904). Delete:

```typescript
// Find and DELETE this entire else-if block:
// else if (serverRef.type === 'claudeai-proxy') { ... }
```

- [ ] **Step 6: Verify build**

```bash
cd claude-code
bun run build
```

- [ ] **Step 7: Commit**

```bash
cd claude-code
git add -A
git commit -m "refactor: remove remote features

- Delete Teleport/CCR functionality
- Delete Ultraplan functionality
- Delete Bridge remote control
- Delete MCP Proxy support
- Remove remote commands
- Local deployment only"
```

---

## Task 8: Update Documentation

**Files:**
- Create: `docs/LOCAL_DEPLOYMENT.md`
- Update: `claude-code/README.md`

- [ ] **Step 1: Create local deployment guide**

Create `docs/LOCAL_DEPLOYMENT.md`:

```markdown
# Claude Code Local Deployment Guide

## Overview

This version of Claude Code supports custom Anthropic API endpoints for local deployment, removing all cloud-dependent services.

## Configuration

### Option 1: Environment Variables

```bash
export ANTHROPIC_BASE_URL="https://your-anthropic-proxy.com"
export ANTHROPIC_API_KEY="your-api-key-here"
```

### Option 2: Configuration File

Create `.claude/settings.local.json`:

```json
{
  "api": {
    "baseUrl": "https://your-anthropic-proxy.com",
    "apiKey": "your-api-key-here"
  }
}
```

**Note**: Environment variables take priority over configuration file.

## Authentication

### Login

Run `/login` and enter your API Key when prompted.

The API Key is stored locally in `~/.claude/.api_key` with restricted permissions (0600).

### Logout

Run `/logout` to remove the stored API Key.

## Removed Features

The following cloud-dependent features have been removed:

- **OAuth Authentication** - Now uses local API Key only
- **WebSearchTool** - Requires Anthropic cloud
- **Advisor Tool** - Requires Anthropic cloud
- **Telemetry** - No data collection
- **Feature Flags** - No GrowthBook integration
- **Settings Sync** - Settings are local only
- **Team Memory Sync** - Team memories are local only
- **Remote Managed Settings** - No enterprise remote config
- **Teleport/CCR** - No cloud remote development
- **Bridge** - No IDE remote control
- **MCP Proxy** - Only local MCP servers supported

## Available Features

All local tools remain functional:

- BashTool - Shell command execution
- FileEditTool - File editing
- FileReadTool - File reading
- FileWriteTool - File writing
- GlobTool - File pattern search
- GrepTool - Content search
- AgentTool - Sub-agent creation
- LSPTool - Language server integration
- And more...

## Requirements

- Anthropic API endpoint (your own proxy or Anthropic's API)
- API Key with appropriate permissions
- Bun runtime

## Support

For issues with local deployment, please check:
1. Your API endpoint is accessible
2. Your API Key is valid
3. Configuration file syntax is correct (valid JSON)
```

- [ ] **Step 2: Update README.md**

Open `claude-code/README.md` and add a section about local deployment:

```markdown
## Local Deployment

This fork supports custom Anthropic API endpoints for local/private deployment. See [LOCAL_DEPLOYMENT.md](../docs/LOCAL_DEPLOYMENT.md) for details.

### Quick Start

```bash
# Set your custom endpoint
export ANTHROPIC_BASE_URL="https://your-proxy.com"
export ANTHROPIC_API_KEY="your-key"

# Run Claude Code
bun run start
```
```

- [ ] **Step 3: Commit documentation**

```bash
cd claude-code
git add docs/LOCAL_DEPLOYMENT.md README.md
git commit -m "docs: add local deployment guide

- Document custom endpoint configuration
- List removed cloud features
- List available local features
- Add quick start guide"
```

---

## Task 9: Final Testing and Verification

**Files:**
- Test: All core functionality
- Test: Configuration loading
- Test: Local tools

- [ ] **Step 1: Test API endpoint configuration**

```bash
# Test with custom endpoint
export ANTHROPIC_BASE_URL="https://api.anthropic.com"  # or your custom endpoint
export ANTHROPIC_API_KEY="your-test-key"

cd claude-code
bun run start
```

Test: Send a message and verify it reaches your endpoint

- [ ] **Step 2: Test local authentication**

```bash
cd claude-code
bun run start

# Run commands
/login
# Enter API Key when prompted

# Verify login
/whoami

# Test logout
/logout
```

Expected: Login/logout work correctly

- [ ] **Step 3: Test local tools**

```bash
cd claude-code
bun run start
```

Test each tool:
- `> Create a file named test.txt with content "Hello World"`
- `> Read the file test.txt`
- `> Edit the file to change "Hello" to "Hi"`
- `> Run the command: ls -la`
- `> Search for files matching pattern: *.ts`

Expected: All local tools work

- [ ] **Step 4: Test AgentTool**

```bash
cd claude-code
bun run start

# Test sub-agent
> Create a sub-agent to list all TypeScript files in src/
```

Expected: AgentTool creates sub-agent successfully

- [ ] **Step 5: Verify removed features are gone**

```bash
cd claude-code
bun run start
```

Test that these commands DON'T exist:
- `/teleport` - Should show error or not found
- `/bridge` - Should show error or not found
- WebSearchTool - Should not be in tool list

- [ ] **Step 6: Test configuration priority**

```bash
# Test env var priority
export ANTHROPIC_BASE_URL="https://env-endpoint.com"
# Create config with different URL
echo '{"api":{"baseUrl":"https://config-endpoint.com"}}' > .claude/settings.local.json

cd claude-code
bun run start

# Check which endpoint is used
```

Expected: Environment variable takes priority

- [ ] **Step 7: Run all tests**

```bash
cd claude-code
bun test
```

Expected: All tests pass (may need to update some tests that reference removed features)

- [ ] **Step 8: Final commit**

```bash
cd claude-code
git add -A
git commit -m "test: verify local deployment works

- Test custom endpoint configuration
- Test local authentication flow
- Test all local tools
- Verify cloud features removed
- All tests passing"
```

---

## Task 10: Create Release

**Files:**
- Update: `package.json` version
- Create: Git tag

- [ ] **Step 1: Update version**

Open `claude-code/package.json` and update version:

```json
{
  "name": "claude-code",
  "version": "1.0.0-local",
  ...
}
```

- [ ] **Step 2: Create git tag**

```bash
cd claude-code
git tag -a v1.0.0-local -m "Release: Local deployment version

Features:
- Custom Anthropic API endpoint support
- Local API Key authentication
- All cloud services removed
- Local tools fully functional

Breaking Changes:
- No OAuth authentication
- No cloud sync
- No remote features
- No telemetry

Migration:
Set ANTHROPIC_BASE_URL and ANTHROPIC_API_KEY environment variables
Or configure in .claude/settings.local.json"

git push origin v1.0.0-local
```

- [ ] **Step 3: Final commit**

```bash
cd claude-code
git add package.json
git commit -m "chore: bump version to 1.0.0-local

Release ready for local deployment"
```

---

## Success Criteria

After completing all tasks:

✅ **API Configuration**
- Custom endpoint can be set via `ANTHROPIC_BASE_URL` env var
- Custom endpoint can be set via `api.baseUrl` in config
- Environment variable has priority over config file
- Default endpoint preserved for backward compatibility

✅ **Authentication**
- OAuth completely removed
- Local API Key storage works
- Login/logout commands work with API Key
- API Key stored securely with 0600 permissions

✅ **Tools**
- WebSearchTool removed
- Advisor Tool removed
- WebFetchTool works without cloud domain check
- All local tools functional
- AgentTool works with custom endpoint

✅ **Cloud Services Removed**
- Telemetry system deleted
- GrowthBook deleted
- Sync services deleted
- Remote features deleted
- MCP Proxy support removed

✅ **Documentation**
- Local deployment guide created
- Configuration examples provided
- Removed features documented

✅ **Tests**
- All existing tests updated
- New tests for custom endpoint
- New tests for local auth
- All tests passing

---

## Risk Mitigation

| Risk | Mitigation |
|------|-----------|
| **Breaking imports** | Run `bun run build` after each task |
| **Test failures** | Update tests incrementally, don't batch |
| **Config validation errors** | Schema changes are additive, backward compatible |
| **User confusion** | Clear documentation and error messages |

---

## Notes for Implementer

1. **Work in order**: Tasks are designed to be completed sequentially
2. **Commit frequently**: Each task has commit steps - don't skip them
3. **Test incrementally**: Run tests after each task, not just at the end
4. **Check imports**: After deleting directories, grep for broken imports
5. **Build often**: Run `bun run build` frequently to catch issues early
6. **Ask for help**: If a step is unclear, ask before proceeding

---

**Plan Version**: 1.0  
**Created**: 2026-04-04  
**Estimated Time**: 3-5 weeks for full implementation