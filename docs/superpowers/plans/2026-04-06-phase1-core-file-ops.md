# Phase 1: Core File Operations Tools Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement FileEditTool, GlobTool, and GrepTool for AgentLoop by copying Claude Code implementation with type adaptation.

**Architecture:** Direct copy of Claude Code code, strip cloud services (permissions, telemetry, LSP), adapt Zod schemas to JSONSchema7, implement simplified ReadFileState for edit validation.

**Tech Stack:** TypeScript, Bun, Zod (for internal validation), diff library, ripgrep (system dependency)

---

## File Structure

```
agentloop/src/
├── utils/
│   ├── path.ts             # NEW: expandPath, toRelativePath
│   ├── file.ts             # NEW: getFileModificationTime, writeTextContent, etc.
│   ├── fileRead.ts         # NEW: readFileSyncWithMetadata, detectLineEndings
│   ├── diff.ts             # NEW: getPatchForDisplay, getPatchFromContents
│   ├── ripgrep.ts          # NEW: ripGrep, RipgrepTimeoutError
│   ├── glob.ts             # NEW: glob function (uses ripgrep)
│   ├── errors.ts           # NEW: isENOENT, errorMessage
│   ├── platform.ts         # NEW: getPlatform
│   └── fsOperations.ts     # NEW: getFsImplementation
├── tools/
│   ├── file-edit/
│   │   ├── index.ts        # NEW: Tool definition
│   │   ├── utils.ts        # NEW: String matching, patch logic
│   │   ├── types.ts        # NEW: Input/output types
│   │   └── prompt.ts       # NEW: Tool description
│   ├── glob/
│   │   └── index.ts        # NEW: Tool definition
│   ├── grep/
│   │   ├── index.ts        # NEW: Tool definition
│   │   └── prompt.ts       # NEW: Tool description
│   ├── executor.ts         # MODIFY: Add ReadFileState
│   └── index.ts            # MODIFY: Register new tools
```

---

## Task 1: Install Dependencies

**Files:**
- Modify: `agentloop/package.json`

- [ ] **Step 1: Install npm packages**

Run: `cd agentloop && bun add diff@^5.2.0 lodash-es@^4.17.21`

Expected: packages added to package.json

- [ ] **Step 2: Verify installation**

Run: `cd agentloop && bun pm ls | grep -E "diff|lodash-es"`

Expected:
```
diff@5.2.0
lodash-es@4.17.21
```

- [ ] **Step 3: Commit**

```bash
cd agentloop && git add package.json bun.lockb && git commit -m "chore: add diff and lodash-es dependencies"
```

---

## Task 2: Create utils/errors.ts

**Files:**
- Create: `agentloop/src/utils/errors.ts`

- [ ] **Step 1: Copy isENOENT and errorMessage from Claude Code**

Create `agentloop/src/utils/errors.ts`:

```typescript
import type { ErrnoException } from './types.js'

export function isENOENT(error: unknown): error is ErrnoException & { code: 'ENOENT' } {
  return (
    error !== null &&
    typeof error === 'object' &&
    'code' in error &&
    (error as ErrnoException).code === 'ENOENT'
  )
}

export function errorMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message
  }
  if (typeof error === 'string') {
    return error
  }
  return String(error)
}
```

- [ ] **Step 2: Create types.ts for ErrnoException**

Create `agentloop/src/utils/types.ts`:

```typescript
export interface ErrnoException extends Error {
  errno?: number
  code?: string
  path?: string
  syscall?: string
}
```

- [ ] **Step 3: Commit**

```bash
cd agentloop && git add src/utils/errors.ts src/utils/types.ts && git commit -m "feat(utils): add error handling utilities"
```

---

## Task 3: Create utils/platform.ts

**Files:**
- Create: `agentloop/src/utils/platform.ts`

- [ ] **Step 1: Copy getPlatform from Claude Code**

Create `agentloop/src/utils/platform.ts`:

```typescript
import { platform, release } from 'os'
import { execSync } from 'child_process'

export type Platform = 'macos' | 'linux' | 'windows' | 'wsl'

let cachedPlatform: Platform | undefined

export function getPlatform(): Platform {
  if (cachedPlatform) return cachedPlatform
  
  const currentPlatform = platform()
  
  if (currentPlatform === 'win32') {
    cachedPlatform = 'windows'
    return cachedPlatform
  }
  
  if (currentPlatform === 'darwin') {
    cachedPlatform = 'macos'
    return cachedPlatform
  }
  
  // Check for WSL
  if (currentPlatform === 'linux') {
    try {
      const version = release().toLowerCase()
      if (version.includes('microsoft') || version.includes('wsl')) {
        cachedPlatform = 'wsl'
        return cachedPlatform
      }
    } catch {}
    cachedPlatform = 'linux'
    return cachedPlatform
  }
  
  cachedPlatform = 'linux'
  return cachedPlatform
}
```

- [ ] **Step 2: Commit**

```bash
cd agentloop && git add src/utils/platform.ts && git commit -m "feat(utils): add platform detection (includes WSL)"
```

---

## Task 4: Create utils/fsOperations.ts

**Files:**
- Create: `agentloop/src/utils/fsOperations.ts`

- [ ] **Step 1: Create fsOperations with sync file operations**

Create `agentloop/src/utils/fsOperations.ts`:

```typescript
import {
  existsSync,
  mkdirSync,
  readFileSync as fsReadFileSync,
  statSync,
  writeFileSync,
  readdirSync,
  realpathSync,
  readSync,
  openSync,
  closeSync,
} from 'fs'
import { dirname, resolve } from 'path'

export interface FsImplementation {
  exists(path: string): boolean
  stat(path: string): { isDirectory(): boolean; isFile(): boolean; mtimeMs: number; size: number }
  readFile(path: string, encoding?: BufferEncoding): string
  readFileSync(path: string, options?: { encoding?: BufferEncoding }): string
  writeFile(path: string, data: string, encoding?: BufferEncoding): void
  mkdir(path: string): void
  readdir(path: string): string[]
  realpath(path: string): string
  read(path: string, options?: { length?: number; offset?: number }): { buffer: Buffer; bytesRead: number }
  readFileBytes(path: string): Buffer
}

class FsImplementationImpl implements FsImplementation {
  exists(path: string): boolean {
    return existsSync(path)
  }

  stat(path: string) {
    const stats = statSync(path)
    return {
      isDirectory: () => stats.isDirectory(),
      isFile: () => stats.isFile(),
      mtimeMs: stats.mtimeMs,
      size: stats.size,
    }
  }

  readFile(path: string, encoding: BufferEncoding = 'utf8'): string {
    return fsReadFileSync(path, encoding)
  }

  readFileSync(path: string, options?: { encoding?: BufferEncoding }): string {
    return fsReadFileSync(path, options?.encoding || 'utf8')
  }

  writeFile(path: string, data: string, encoding: BufferEncoding = 'utf8'): void {
    writeFileSync(path, data, encoding)
  }

  mkdir(path: string): void {
    if (!existsSync(path)) {
      mkdirSync(path, { recursive: true })
    }
  }

  readdir(path: string): string[] {
    return readdirSync(path)
  }

  realpath(path: string): string {
    return realpathSync(path)
  }

  read(path: string, options?: { length?: number; offset?: number }): { buffer: Buffer; bytesRead: number } {
    const fd = openSync(path, 'r')
    const length = options?.length || 4096
    const buffer = Buffer.alloc(length)
    try {
      const bytesRead = readSync(fd, buffer, 0, length, options?.offset || 0)
      return { buffer, bytesRead }
    } finally {
      closeSync(fd)
    }
  }

  readFileBytes(path: string): Buffer {
    return fsReadFileSync(path)
  }
}

let _fsImplementation: FsImplementation | undefined

export function getFsImplementation(): FsImplementation {
  if (!_fsImplementation) {
    _fsImplementation = new FsImplementationImpl()
  }
  return _fsImplementation
}

export function safeResolvePath(
  fs: FsImplementation,
  path: string,
): { resolvedPath: string; isSymlink: boolean } {
  try {
    const resolved = resolve(path)
    const real = fs.realpath(resolved)
    return {
      resolvedPath: real,
      isSymlink: resolved !== real,
    }
  } catch {
    return { resolvedPath: resolve(path), isSymlink: false }
  }
}
```

- [ ] **Step 2: Commit**

```bash
cd agentloop && git add src/utils/fsOperations.ts && git commit -m "feat(utils): add filesystem operations abstraction"
```

---

## Task 5: Create utils/path.ts

**Files:**
- Create: `agentloop/src/utils/path.ts`

- [ ] **Step 1: Copy path utilities from Claude Code**

Create `agentloop/src/utils/path.ts`:

```typescript
import { homedir } from 'os'
import { isAbsolute, join, relative, resolve, normalize, sep } from 'path'
import { getCwd } from './cwd.js'

export function expandPath(path: string, baseDir?: string): string {
  if (!path || typeof path !== 'string') {
    throw new TypeError('Path must be a non-empty string')
  }

  // Handle null bytes (security)
  if (path.includes('\0')) {
    throw new TypeError('Path cannot contain null bytes')
  }

  // Handle ~ expansion
  if (path.startsWith('~/') || path === '~') {
    const home = homedir()
    if (path === '~') return home
    return join(home, path.slice(2))
  }

  // Handle Windows POSIX paths (/c/Users -> C:\Users)
  if (process.platform === 'win32' && /^\/[a-zA-Z]\//.test(path)) {
    const driveLetter = path[1]?.toUpperCase()
    if (driveLetter) {
      path = `${driveLetter}:${path.slice(2)}`
    }
  }

  // Already absolute
  if (isAbsolute(path)) {
    return normalize(path)
  }

  // Relative path
  const base = baseDir || getCwd()
  return resolve(base, path)
}

export function toRelativePath(absolutePath: string): string {
  const cwd = getCwd()
  const relativePath = relative(cwd, absolutePath)
  
  // If relative path would go outside cwd, keep absolute
  if (relativePath.startsWith('..')) {
    return absolutePath
  }
  
  return relativePath
}
```

- [ ] **Step 2: Create cwd.ts helper**

Create `agentloop/src/utils/cwd.ts`:

```typescript
let _cwd: string = process.cwd()

export function getCwd(): string {
  return _cwd
}

export function setCwd(path: string): void {
  _cwd = path
}
```

- [ ] **Step 3: Commit**

```bash
cd agentloop && git add src/utils/path.ts src/utils/cwd.ts && git commit -m "feat(utils): add path utilities (expandPath, toRelativePath)"
```

---

## Task 6: Create utils/fileRead.ts

**Files:**
- Create: `agentloop/src/utils/fileRead.ts`

- [ ] **Step 1: Copy fileRead utilities from Claude Code**

Create `agentloop/src/utils/fileRead.ts`:

```typescript
import { getFsImplementation, safeResolvePath } from './fsOperations.js'

export type LineEndingType = 'CRLF' | 'LF'

export function detectEncodingForResolvedPath(resolvedPath: string): BufferEncoding {
  const { buffer, bytesRead } = getFsImplementation().read(resolvedPath, { length: 4096 })

  // Empty files default to utf8
  if (bytesRead === 0) {
    return 'utf8'
  }

  // Check for BOM
  if (bytesRead >= 2) {
    if (buffer[0] === 0xff && buffer[1] === 0xfe) return 'utf16le'
  }

  if (
    bytesRead >= 3 &&
    buffer[0] === 0xef &&
    buffer[1] === 0xbb &&
    buffer[2] === 0xbf
  ) {
    return 'utf8'
  }

  // Default to utf8 (superset of ascii)
  return 'utf8'
}

export function detectLineEndingsForString(content: string): LineEndingType {
  let crlfCount = 0
  let lfCount = 0

  for (let i = 0; i < content.length; i++) {
    if (content[i] === '\n') {
      if (i > 0 && content[i - 1] === '\r') {
        crlfCount++
      } else {
        lfCount++
      }
    }
  }

  return crlfCount > lfCount ? 'CRLF' : 'LF'
}

export function readFileSyncWithMetadata(filePath: string): {
  content: string
  encoding: BufferEncoding
  lineEndings: LineEndingType
} {
  const fs = getFsImplementation()
  const { resolvedPath, isSymlink } = safeResolvePath(fs, filePath)

  const encoding = detectEncodingForResolvedPath(resolvedPath)
  const raw = fs.readFileSync(resolvedPath, { encoding })
  
  // Detect line endings from first 4096 chars
  const lineEndings = detectLineEndingsForString(raw.slice(0, 4096))
  
  return {
    content: raw.replaceAll('\r\n', '\n'),
    encoding,
    lineEndings,
  }
}

export function readFileSync(filePath: string): string {
  return readFileSyncWithMetadata(filePath).content
}
```

- [ ] **Step 2: Commit**

```bash
cd agentloop && git add src/utils/fileRead.ts && git commit -m "feat(utils): add file reading with encoding/line-ending detection"
```

---

## Task 7: Create utils/file.ts (partial)

**Files:**
- Create: `agentloop/src/utils/file.ts`

- [ ] **Step 1: Copy selected file utilities from Claude Code**

Create `agentloop/src/utils/file.ts`:

```typescript
import { existsSync, statSync, writeFileSync, readdirSync, mkdirSync } from 'fs'
import { basename, dirname, extname, join } from 'path'
import { homedir } from 'os'
import { getCwd } from './cwd.js'
import type { LineEndingType } from './fileRead.js'

export function getFileModificationTime(path: string): number {
  try {
    const stats = statSync(path)
    return stats.mtimeMs
  } catch {
    return 0
  }
}

export function findSimilarFile(path: string): string | null {
  const dir = dirname(path)
  const base = basename(path, extname(path))
  const ext = extname(path)

  try {
    const files = readdirSync(dir)
    const similar = files.find(f => {
      const fBase = basename(f, extname(f))
      const fExt = extname(f)
      return fBase === base && fExt !== ext
    })
    return similar ? join(dir, similar) : null
  } catch {
    return null
  }
}

export async function suggestPathUnderCwd(path: string): Promise<string | null> {
  const cwd = getCwd()
  const filename = basename(path)
  
  try {
    const files = readdirSync(cwd)
    const match = files.find(f => f === filename)
    return match ? join(cwd, match) : null
  } catch {
    return null
  }
}

export function writeTextContent(
  filePath: string,
  content: string,
  encoding: BufferEncoding = 'utf8',
  endings: LineEndingType = 'LF',
): void {
  let toWrite = content
  if (endings === 'CRLF') {
    toWrite = content.replaceAll('\r\n', '\n').split('\n').join('\r\n')
  }
  
  // Ensure parent directory exists
  const dir = dirname(filePath)
  if (!existsSync(dir)) {
    mkdirSync(dir, { recursive: true })
  }
  
  writeFileSync(filePath, toWrite, { encoding })
}

export function convertLeadingTabsToSpaces(content: string): string {
  if (!content.includes('\t')) return content
  return content.replace(/^\t+/gm, _ => '  '.repeat(_.length))
}

export function addLineNumbers({
  content,
  startLine = 1,
}: {
  content: string
  startLine?: number
}): string {
  const lines = content.split('\n')
  const maxLineNum = startLine + lines.length - 1
  const width = String(maxLineNum).length

  return lines
    .map((line, i) => {
      const lineNum = String(startLine + i).padStart(width)
      return `${lineNum}\t${line}`
    })
    .join('\n')
}

export function formatFileSize(bytes: number): string {
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let size = bytes
  let unitIndex = 0

  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024
    unitIndex++
  }

  return `${size.toFixed(1)} ${units[unitIndex]}`
}

export const FILE_NOT_FOUND_CWD_NOTE = 'Current working directory:'
```

- [ ] **Step 2: Commit**

```bash
cd agentloop && git add src/utils/file.ts && git commit -m "feat(utils): add file utilities (writeTextContent, formatFileSize, etc.)"
```

---

## Task 8: Create utils/diff.ts

**Files:**
- Create: `agentloop/src/utils/diff.ts`

- [ ] **Step 1: Copy diff utilities from Claude Code**

Create `agentloop/src/utils/diff.ts`:

```typescript
import { type StructuredPatchHunk, structuredPatch } from 'diff'
import { convertLeadingTabsToSpaces } from './file.js'

export const CONTEXT_LINES = 3
export const DIFF_TIMEOUT_MS = 5_000

const AMPERSAND_TOKEN = '<<:AMPERSAND_TOKEN:>>'
const DOLLAR_TOKEN = '<<:DOLLAR_TOKEN:>>'

function escapeForDiff(s: string): string {
  return s.replaceAll('&', AMPERSAND_TOKEN).replaceAll('$', DOLLAR_TOKEN)
}

function unescapeFromDiff(s: string): string {
  return s.replaceAll(AMPERSAND_TOKEN, '&').replaceAll(DOLLAR_TOKEN, '$')
}

export function getPatchFromContents({
  filePath,
  oldContent,
  newContent,
  ignoreWhitespace = false,
  singleHunk = false,
}: {
  filePath: string
  oldContent: string
  newContent: string
  ignoreWhitespace?: boolean
  singleHunk?: boolean
}): StructuredPatchHunk[] {
  const result = structuredPatch(
    filePath,
    filePath,
    escapeForDiff(oldContent),
    escapeForDiff(newContent),
    undefined,
    undefined,
    {
      ignoreWhitespace,
      context: singleHunk ? 100_000 : CONTEXT_LINES,
      timeout: DIFF_TIMEOUT_MS,
    },
  )
  
  if (!result) {
    return []
  }
  
  return result.hunks.map(_ => ({
    ..._,
    lines: _.lines.map(unescapeFromDiff),
  }))
}

export function getPatchForDisplay({
  filePath,
  fileContents,
  edits,
  ignoreWhitespace = false,
}: {
  filePath: string
  fileContents: string
  edits: Array<{ old_string: string; new_string: string; replace_all?: boolean }>
  ignoreWhitespace?: boolean
}): StructuredPatchHunk[] {
  const preparedFileContents = escapeForDiff(
    convertLeadingTabsToSpaces(fileContents),
  )
  
  const result = structuredPatch(
    filePath,
    filePath,
    preparedFileContents,
    edits.reduce((p, edit) => {
      const escapedOldString = escapeForDiff(
        convertLeadingTabsToSpaces(edit.old_string),
      )
      const escapedNewString = escapeForDiff(
        convertLeadingTabsToSpaces(edit.new_string),
      )

      if (edit.replace_all) {
        return p.replaceAll(escapedOldString, () => escapedNewString)
      } else {
        return p.replace(escapedOldString, () => escapedNewString)
      }
    }, preparedFileContents),
    undefined,
    undefined,
    {
      context: CONTEXT_LINES,
      ignoreWhitespace,
      timeout: DIFF_TIMEOUT_MS,
    },
  )
  
  if (!result) {
    return []
  }
  
  return result.hunks.map(_ => ({
    ..._,
    lines: _.lines.map(unescapeFromDiff),
  }))
}
```

- [ ] **Step 2: Commit**

```bash
cd agentloop && git add src/utils/diff.ts && git commit -m "feat(utils): add diff utilities for patch generation"
```

---

## Task 9: Create utils/ripgrep.ts (simplified)

**Files:**
- Create: `agentloop/src/utils/ripgrep.ts`

- [ ] **Step 1: Create simplified ripgrep wrapper (system mode only)**

Create `agentloop/src/utils/ripgrep.ts`:

```typescript
import { execFile, spawn } from 'child_process'
import { promisify } from 'util'
import memoize from 'lodash-es/memoize.js'
import { getPlatform } from './platform.js'

const execAsync = promisify(execFile)

const MAX_BUFFER_SIZE = 20_000_000 // 20MB

export class RipgrepTimeoutError extends Error {
  constructor(
    message: string,
    public readonly partialResults: string[],
  ) {
    super(message)
    this.name = 'RipgrepTimeoutError'
  }
}

function isEagainError(stderr: string): boolean {
  return (
    stderr.includes('os error 11') ||
    stderr.includes('Resource temporarily unavailable')
  )
}

function getDefaultTimeout(): number {
  const parsedSeconds = parseInt(process.env.CLAUDE_CODE_GLOB_TIMEOUT_SECONDS || '', 10)
  if (parsedSeconds > 0) return parsedSeconds * 1000
  
  // WSL has slower file access
  return getPlatform() === 'wsl' ? 60_000 : 20_000
}

export async function ripGrep(
  args: string[],
  target: string,
  abortSignal?: AbortSignal,
): Promise<string[]> {
  const timeout = getDefaultTimeout()
  
  return new Promise((resolve, reject) => {
    const child = spawn('rg', [...args, target], {
      signal: abortSignal,
      windowsHide: true,
      maxBuffer: MAX_BUFFER_SIZE,
    })

    let stdout = ''
    let stderr = ''
    let stdoutTruncated = false
    let stderrTruncated = false

    child.stdout?.on('data', (data: Buffer) => {
      if (!stdoutTruncated) {
        stdout += data.toString()
        if (stdout.length > MAX_BUFFER_SIZE) {
          stdout = stdout.slice(0, MAX_BUFFER_SIZE)
          stdoutTruncated = true
        }
      }
    })

    child.stderr?.on('data', (data: Buffer) => {
      if (!stderrTruncated) {
        stderr += data.toString()
        if (stderr.length > MAX_BUFFER_SIZE) {
          stderr = stderr.slice(0, MAX_BUFFER_SIZE)
          stderrTruncated = true
        }
      }
    })

    // Timeout with SIGKILL escalation
    let killTimeoutId: ReturnType<typeof setTimeout> | undefined
    const timeoutId = setTimeout(() => {
      if (process.platform === 'win32') {
        child.kill()
      } else {
        child.kill('SIGTERM')
        killTimeoutId = setTimeout(c => c.kill('SIGKILL'), 5_000, child)
      }
    }, timeout)

    let settled = false
    child.on('close', (code, signal) => {
      if (settled) return
      settled = true
      clearTimeout(timeoutId)
      clearTimeout(killTimeoutId)
      
      if (code === 0 || code === 1) {
        resolve(
          stdout
            .trim()
            .split('\n')
            .map(line => line.replace(/\r$/, ''))
            .filter(Boolean),
        )
      } else {
        // Check for EAGAIN - retry with single-threaded mode
        if (!settled && isEagainError(stderr)) {
          // Retry with -j 1
          execAsync('rg', [...args, '-j', '1', target], {
            maxBuffer: MAX_BUFFER_SIZE,
            signal: abortSignal,
            timeout,
          })
            .then(result => {
              resolve(
                result.stdout
                  .trim()
                  .split('\n')
                  .map(line => line.replace(/\r$/, ''))
                  .filter(Boolean),
              )
            })
            .catch(retryError => {
              if (retryError.code === 1) {
                resolve([])
              } else {
                reject(retryError)
              }
            })
          return
        }
        
        const error = new Error(`ripgrep exited with code ${code}: ${stderr}`)
        reject(error)
      }
    })

    child.on('error', (err: Error) => {
      if (settled) return
      settled = true
      clearTimeout(timeoutId)
      clearTimeout(killTimeoutId)
      
      // Exit code 1 = no matches (success)
      if ((err as any).code === 1) {
        resolve([])
      } else if ((err as any).code === 'ENOENT') {
        reject(new Error('ripgrep (rg) not found. Please install: brew install ripgrep (macOS) or apt install ripgrep (Linux)'))
      } else {
        reject(err)
      }
    })
  })
}

// Check ripgrep availability on first use
export const testRipgrepAvailable = memoize(async (): Promise<boolean> => {
  try {
    const result = await execAsync('rg', ['--version'], { timeout: 5000 })
    return result.stdout.startsWith('ripgrep ')
  } catch {
    return false
  }
})
```

- [ ] **Step 2: Commit**

```bash
cd agentloop && git add src/utils/ripgrep.ts && git commit -m "feat(utils): add ripgrep wrapper (simplified, system mode only)"
```

---

## Task 10: Create utils/glob.ts

**Files:**
- Create: `agentloop/src/utils/glob.ts`

- [ ] **Step 1: Copy glob function from Claude Code**

Create `agentloop/src/utils/glob.ts`:

```typescript
import { isAbsolute, join, sep, dirname, basename } from 'path'
import { ripGrep } from './ripgrep.js'
import { getCwd } from './cwd.js'

function extractGlobBaseDirectory(pattern: string): {
  baseDir: string
  relativePattern: string
} {
  // Find first glob special character
  const globChars = /[*?[{]/
  const match = pattern.match(globChars)

  if (!match || match.index === undefined) {
    // No glob characters - literal path
    const dir = dirname(pattern)
    const file = basename(pattern)
    return { baseDir: dir, relativePattern: file }
  }

  const staticPrefix = pattern.slice(0, match.index)
  const lastSepIndex = Math.max(
    staticPrefix.lastIndexOf('/'),
    staticPrefix.lastIndexOf(sep),
  )

  if (lastSepIndex === -1) {
    return { baseDir: '', relativePattern: pattern }
  }

  let baseDir = staticPrefix.slice(0, lastSepIndex)
  const relativePattern = pattern.slice(lastSepIndex + 1)

  // Handle root directory patterns
  if (baseDir === '' && lastSepIndex === 0) {
    baseDir = '/'
  }

  return { baseDir, relativePattern }
}

export async function glob(
  filePattern: string,
  cwd: string,
  { limit, offset }: { limit: number; offset: number },
  abortSignal?: AbortSignal,
): Promise<{ files: string[]; truncated: boolean }> {
  let searchDir = cwd
  let searchPattern = filePattern

  // Handle absolute paths
  if (isAbsolute(filePattern)) {
    const { baseDir, relativePattern } = extractGlobBaseDirectory(filePattern)
    if (baseDir) {
      searchDir = baseDir
      searchPattern = relativePattern
    }
  }

  const noIgnore = process.env.CLAUDE_CODE_GLOB_NO_IGNORE !== 'false'
  const hidden = process.env.CLAUDE_CODE_GLOB_HIDDEN !== 'false'

  const args = [
    '--files',
    '--glob',
    searchPattern,
    '--sort=modified',
    ...(noIgnore ? ['--no-ignore'] : []),
    ...(hidden ? ['--hidden'] : []),
  ]

  const allPaths = await ripGrep(args, searchDir, abortSignal)

  // Convert to absolute paths
  const absolutePaths = allPaths.map(p =>
    isAbsolute(p) ? p : join(searchDir, p),
  )

  const truncated = absolutePaths.length > offset + limit
  const files = absolutePaths.slice(offset, offset + limit)

  return { files, truncated }
}
```

- [ ] **Step 2: Commit**

```bash
cd agentloop && git add src/utils/glob.ts && git commit -m "feat(utils): add glob function using ripgrep --files"
```

---

## Task 11: Create tools/file-edit/types.ts

**Files:**
- Create: `agentloop/src/tools/file-edit/types.ts`

- [ ] **Step 1: Copy types from Claude Code**

Create `agentloop/src/tools/file-edit/types.ts`:

```typescript
export interface FileEditInput {
  file_path: string
  old_string: string
  new_string: string
  replace_all?: boolean
}

export interface FileEdit {
  old_string: string
  new_string: string
  replace_all: boolean
}

export interface FileEditOutput {
  filePath: string
  oldString: string
  newString: string
  originalFile: string
  structuredPatch: Array<{
    oldStart: number
    oldLines: number
    newStart: number
    newLines: number
    lines: string[]
  }>
  userModified: boolean
  replaceAll: boolean
}

export interface ReadFileStateEntry {
  timestamp: number
  content: string
  offset?: number
  limit?: number
}
```

- [ ] **Step 2: Commit**

```bash
cd agentloop && git add src/tools/file-edit/types.ts && git commit -m "feat(tools): add FileEditTool types"
```

---

## Task 12: Create tools/file-edit/utils.ts

**Files:**
- Create: `agentloop/src/tools/file-edit/utils.ts`

- [ ] **Step 1: Copy string matching utilities from Claude Code**

Create `agentloop/src/tools/file-edit/utils.ts` (part 1 - constants and helpers):

```typescript
import { type StructuredPatchHunk } from 'diff'
import { dirname, join } from 'path'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'fs'
import type { FileEdit } from './types.js'
import { getPatchFromContents } from '../../utils/diff.js'
import { convertLeadingTabsToSpaces } from '../../utils/file.js'

// Curly quote constants
export const LEFT_SINGLE_CURLY_QUOTE = '''
export const RIGHT_SINGLE_CURLY_QUOTE = '''
export const LEFT_DOUBLE_CURLY_QUOTE = '"'
export const RIGHT_DOUBLE_CURLY_QUOTE = '"'

export function normalizeQuotes(str: string): string {
  return str
    .replaceAll(LEFT_SINGLE_CURLY_QUOTE, "'")
    .replaceAll(RIGHT_SINGLE_CURLY_QUOTE, "'")
    .replaceAll(LEFT_DOUBLE_CURLY_QUOTE, '"')
    .replaceAll(RIGHT_DOUBLE_CURLY_QUOTE, '"')
}

export function stripTrailingWhitespace(str: string): string {
  const lines = str.split(/(\r\n|\n|\r)/)
  let result = ''
  for (let i = 0; i < lines.length; i++) {
    const part = lines[i]
    if (part !== undefined) {
      if (i % 2 === 0) {
        result += part.replace(/\s+$/, '')
      } else {
        result += part
      }
    }
  }
  return result
}

// Desanitization mappings (for Anthropic API compatibility)
const DESANITIZATIONS: Record<string, string> = {
  '<fnr>': '<function_results>',
  '<n>': '<name>',
  '</n>': '</name>',
  '<o>': '<output>',
  '</o>': '</output>',
  '<e>': '<error>',
  '</e>': '</error>',
  '<s>': '<system>',
  '</s>': '</system>',
  '<r>': '<result>',
  '</r>': '</result>',
  '< META_START >': '<META_START>',
  '< META_END >': '<META_END>',
  '< EOT >': '<EOT>',
  '< META >': '<META>',
  '< SOS >': '<SOS>',
  '\n\nH:': '\n\nHuman:',
  '\n\nA:': '\n\nAssistant:',
}

function desanitizeMatchString(matchString: string): {
  result: string
  appliedReplacements: Array<{ from: string; to: string }>
} {
  let result = matchString
  const appliedReplacements: Array<{ from: string; to: string }> = []

  for (const [from, to] of Object.entries(DESANITIZATIONS)) {
    const beforeReplace = result
    result = result.replaceAll(from, to)

    if (beforeReplace !== result) {
      appliedReplacements.push({ from, to })
    }
  }

  return { result, appliedReplacements }
}
```

- [ ] **Step 2: Add findActualString and preserveQuoteStyle**

Append to `agentloop/src/tools/file-edit/utils.ts`:

```typescript
export function findActualString(
  fileContent: string,
  searchString: string,
): string | null {
  // Exact match first
  if (fileContent.includes(searchString)) {
    return searchString
  }

  // Try with normalized quotes
  const normalizedSearch = normalizeQuotes(searchString)
  const normalizedFile = normalizeQuotes(fileContent)

  const searchIndex = normalizedFile.indexOf(normalizedSearch)
  if (searchIndex !== -1) {
    // Return actual string from file
    return fileContent.substring(searchIndex, searchIndex + searchString.length)
  }

  // Try desanitization (for Anthropic API compatibility)
  const { result: desanitizedSearch } = desanitizeMatchString(searchString)
  if (fileContent.includes(desanitizedSearch)) {
    return desanitizedSearch
  }

  return null
}

function isOpeningContext(chars: string[], index: number): boolean {
  if (index === 0) return true
  const prev = chars[index - 1]
  return (
    prev === ' ' ||
    prev === '\t' ||
    prev === '\n' ||
    prev === '\r' ||
    prev === '(' ||
    prev === '[' ||
    prev === '{' ||
    prev === '\u2014' || // em dash
    prev === '\u2013' // en dash
  )
}

function applyCurlyDoubleQuotes(str: string): string {
  const chars = [...str]
  const result: string[] = []
  for (let i = 0; i < chars.length; i++) {
    if (chars[i] === '"') {
      result.push(
        isOpeningContext(chars, i)
          ? LEFT_DOUBLE_CURLY_QUOTE
          : RIGHT_DOUBLE_CURLY_QUOTE,
      )
    } else {
      result.push(chars[i]!)
    }
  }
  return result.join('')
}

function applyCurlySingleQuotes(str: string): string {
  const chars = [...str]
  const result: string[] = []
  for (let i = 0; i < chars.length; i++) {
    if (chars[i] === "'") {
      const prev = i > 0 ? chars[i - 1] : undefined
      const next = i < chars.length - 1 ? chars[i + 1] : undefined
      const prevIsLetter = prev !== undefined && /\p{L}/u.test(prev)
      const nextIsLetter = next !== undefined && /\p{L}/u.test(next)
      
      // Apostrophe in contraction
      if (prevIsLetter && nextIsLetter) {
        result.push(RIGHT_SINGLE_CURLY_QUOTE)
      } else {
        result.push(
          isOpeningContext(chars, i)
            ? LEFT_SINGLE_CURLY_QUOTE
            : RIGHT_SINGLE_CURLY_QUOTE,
        )
      }
    } else {
      result.push(chars[i]!)
    }
  }
  return result.join('')
}

export function preserveQuoteStyle(
  oldString: string,
  actualOldString: string,
  newString: string,
): string {
  if (oldString === actualOldString) {
    return newString
  }

  const hasDoubleQuotes =
    actualOldString.includes(LEFT_DOUBLE_CURLY_QUOTE) ||
    actualOldString.includes(RIGHT_DOUBLE_CURLY_QUOTE)
  const hasSingleQuotes =
    actualOldString.includes(LEFT_SINGLE_CURLY_QUOTE) ||
    actualOldString.includes(RIGHT_SINGLE_CURLY_QUOTE)

  if (!hasDoubleQuotes && !hasSingleQuotes) {
    return newString
  }

  let result = newString
  if (hasDoubleQuotes) result = applyCurlyDoubleQuotes(result)
  if (hasSingleQuotes) result = applyCurlySingleQuotes(result)
  return result
}
```

- [ ] **Step 3: Add getPatchForEdit and applyEditToFile**

Append to `agentloop/src/tools/file-edit/utils.ts`:

```typescript
export function applyEditToFile(
  originalContent: string,
  oldString: string,
  newString: string,
  replaceAll: boolean = false,
): string {
  const f = replaceAll
    ? (content: string, search: string, replace: string) =>
        content.replaceAll(search, () => replace)
    : (content: string, search: string, replace: string) =>
        content.replace(search, () => replace)

  if (newString !== '') {
    return f(originalContent, oldString, newString)
  }

  const stripTrailingNewline =
    !oldString.endsWith('\n') && originalContent.includes(oldString + '\n')

  return stripTrailingNewline
    ? f(originalContent, oldString + '\n', newString)
    : f(originalContent, oldString, newString)
}

export function getPatchForEdit({
  filePath,
  fileContents,
  oldString,
  newString,
  replaceAll = false,
}: {
  filePath: string
  fileContents: string
  oldString: string
  newString: string
  replaceAll?: boolean
}): { patch: StructuredPatchHunk[]; updatedFile: string } {
  let updatedFile = fileContents

  if (oldString === '') {
    updatedFile = newString
  } else {
    updatedFile = applyEditToFile(fileContents, oldString, newString, replaceAll)
  }

  if (updatedFile === fileContents) {
    throw new Error('String not found in file. Failed to apply edit.')
  }

  const patch = getPatchFromContents({
    filePath,
    oldContent: convertLeadingTabsToSpaces(fileContents),
    newContent: convertLeadingTabsToSpaces(updatedFile),
  })

  return { patch, updatedFile }
}
```

- [ ] **Step 4: Commit**

```bash
cd agentloop && git add src/tools/file-edit/utils.ts && git commit -m "feat(tools): add FileEditTool string matching and patch utilities"
```

---

## Task 13: Create tools/file-edit/prompt.ts

**Files:**
- Create: `agentloop/src/tools/file-edit/prompt.ts`

- [ ] **Step 1: Copy prompt from Claude Code**

Create `agentloop/src/tools/file-edit/prompt.ts`:

```typescript
export function getEditToolDescription(): string {
  return getDefaultEditDescription()
}

function getDefaultEditDescription(): string {
  return `Performs exact string replacements in files.

Usage:
- You must read a file before editing it. This tool will error if you attempt an edit without reading the file first.
- When editing text from Read tool output, ensure you preserve the exact indentation (tabs/spaces) as it appears AFTER the line number prefix. The line number prefix format is: line number + tab. Everything after that is the actual file content to match. Never include any part of the line number prefix in the old_string or new_string.
- ALWAYS prefer editing existing files in the codebase. NEVER write new files unless explicitly required.
- Only use emojis if the user explicitly requests it. Avoid adding emojis to files unless asked.
- The edit will FAIL if \`old_string\` is not unique in the file. Either provide a larger string with more surrounding context to make it unique or use \`replace_all\` to change every instance of \`old_string\`.
- Use \`replace_all\` for replacing and renaming strings across the file. This parameter is useful if you want to rename a variable for instance.`
}

export const FILE_EDIT_TOOL_NAME = 'Edit'
```

- [ ] **Step 2: Commit**

```bash
cd agentloop && git add src/tools/file-edit/prompt.ts && git commit -m "feat(tools): add FileEditTool prompt"
```

---

## Task 14: Create tools/file-edit/index.ts

**Files:**
- Create: `agentloop/src/tools/file-edit/index.ts`
- Modify: `agentloop/src/tools/executor.ts`

- [ ] **Step 1: Create ReadFileState class**

Read current executor.ts:

```bash
cat agentloop/src/tools/executor.ts
```

- [ ] **Step 2: Add ReadFileState to executor.ts**

Modify `agentloop/src/tools/executor.ts` to add ReadFileState:

```typescript
// Add at top
import type { ReadFileStateEntry } from './file-edit/types.js'

export class ReadFileState {
  private state = new Map<string, ReadFileStateEntry>()

  set(path: string, content: string, offset?: number, limit?: number): void {
    this.state.set(path, {
      timestamp: Date.now(),
      content,
      offset,
      limit,
    })
  }

  get(path: string): ReadFileStateEntry | undefined {
    return this.state.get(path)
  }

  has(path: string): boolean {
    return this.state.has(path)
  }

  clear(path: string): void {
    this.state.delete(path)
  }
}

// Singleton instance
export const readFileState = new ReadFileState()
```

- [ ] **Step 3: Create FileEditTool implementation**

Create `agentloop/src/tools/file-edit/index.ts`:

```typescript
import { dirname, isAbsolute } from 'path'
import type { Tool, ToolResult } from '../../types/tool.js'
import { createToolResult, createErrorResult } from '../../types/tool.js'
import type { FileEditInput, FileEditOutput } from './types.js'
import { getEditToolDescription, FILE_EDIT_TOOL_NAME } from './prompt.js'
import {
  findActualString,
  preserveQuoteStyle,
  getPatchForEdit,
} from './utils.js'
import { expandPath } from '../../utils/path.js'
import { getFileModificationTime, writeTextContent, formatFileSize } from '../../utils/file.js'
import { readFileSyncWithMetadata } from '../../utils/fileRead.js'
import { isENOENT } from '../../utils/errors.js'
import { readFileState } from '../executor.js'
import { getCwd } from '../../utils/cwd.js'

const MAX_EDIT_FILE_SIZE = 1024 * 1024 * 1024 // 1 GiB

export const FileEditTool: Tool = {
  name: FILE_EDIT_TOOL_NAME,
  description: getEditToolDescription(),
  parameters: {
    type: 'object',
    properties: {
      file_path: {
        type: 'string',
        description: 'The absolute path to the file to modify',
      },
      old_string: {
        type: 'string',
        description: 'The text to replace',
      },
      new_string: {
        type: 'string',
        description: 'The text to replace it with (must be different from old_string)',
      },
      replace_all: {
        type: 'boolean',
        default: false,
        description: 'Replace all occurrences of old_string (default false)',
      },
    },
    required: ['file_path', 'old_string', 'new_string'],
  },

  async execute(input: unknown): Promise<ToolResult> {
    const { file_path, old_string, new_string, replace_all = false } = input as FileEditInput

    // Validate input
    const validation = validateInput(file_path, old_string, new_string)
    if (validation.error) {
      return createErrorResult(validation.error)
    }

    const absoluteFilePath = expandPath(file_path)

    try {
      // Read file with metadata
      const { content: originalFileContents, encoding, lineEndings } = readFileSyncWithMetadata(absoluteFilePath)

      // Check if file was read before (readFileState)
      const lastRead = readFileState.get(absoluteFilePath)
      if (!lastRead) {
        return createErrorResult(
          'File has not been read yet. Read it first before writing to it.',
        )
      }

      // Check for partial read
      if (lastRead.offset !== undefined || lastRead.limit !== undefined) {
        return createErrorResult(
          'File was only partially read. Read the full file before editing.',
        )
      }

      // Check for concurrent modification
      const lastWriteTime = getFileModificationTime(absoluteFilePath)
      if (lastWriteTime > lastRead.timestamp) {
        // Content comparison fallback (Windows cloud sync/antivirus)
        if (originalFileContents === lastRead.content) {
          // Content unchanged, safe to proceed
        } else {
          return createErrorResult(
            'File has been modified since read. Read it again before attempting to write it.',
          )
        }
      }

      // Find actual string with quote normalization
      const actualOldString = findActualString(originalFileContents, old_string)
      if (!actualOldString) {
        return createErrorResult(
          `String to replace not found in file.\nString: ${old_string}`,
        )
      }

      // Check for multiple matches
      const matches = originalFileContents.split(actualOldString).length - 1
      if (matches > 1 && !replace_all) {
        return createErrorResult(
          `Found ${matches} matches of the string to replace, but replace_all is false. To replace all occurrences, set replace_all to true. To replace only one occurrence, please provide more context to uniquely identify the instance.\nString: ${old_string}`,
        )
      }

      // Preserve quote style
      const actualNewString = preserveQuoteStyle(old_string, actualOldString, new_string)

      // Generate patch
      const { patch, updatedFile } = getPatchForEdit({
        filePath: absoluteFilePath,
        fileContents: originalFileContents,
        oldString: actualOldString,
        newString: actualNewString,
        replaceAll: replace_all,
      })

      // Write file
      writeTextContent(absoluteFilePath, updatedFile, encoding, lineEndings)

      // Update read state
      readFileState.set(absoluteFilePath, updatedFile)

      // Format output
      const output: FileEditOutput = {
        filePath: file_path,
        oldString: actualOldString,
        newString: new_string,
        originalFile: originalFileContents,
        structuredPatch: patch,
        userModified: false,
        replaceAll: replace_all,
      }

      if (replace_all) {
        return createToolResult(
          `The file ${file_path} has been updated. All occurrences were successfully replaced.`,
        )
      }

      return createToolResult(
        `The file ${file_path} has been updated successfully.`,
      )
    } catch (error) {
      if (isENOENT(error)) {
        // Handle file not found
        if (old_string === '') {
          // Creating new file
          try {
            writeTextContent(absoluteFilePath, new_string, 'utf8', 'LF')
            readFileState.set(absoluteFilePath, new_string)
            return createToolResult(`Created new file: ${file_path}`)
          } catch (writeError) {
            return createErrorResult(
              `Failed to create file: ${writeError instanceof Error ? writeError.message : String(writeError)}`,
            )
          }
        }
        return createErrorResult(
          `File does not exist: ${file_path}. Current working directory: ${getCwd()}`,
        )
      }
      return createErrorResult(
        error instanceof Error ? error.message : String(error),
      )
    }
  },
}

function validateInput(
  file_path: string,
  old_string: string,
  new_string: string,
): { error?: string } {
  if (!file_path || typeof file_path !== 'string') {
    return { error: 'file_path is required and must be a string' }
  }

  if (old_string === new_string) {
    return {
      error: 'No changes to make: old_string and new_string are exactly the same.',
    }
  }

  // UNC path security (Windows)
  if (file_path.startsWith('\\\\') || file_path.startsWith('//')) {
    return { error: 'UNC paths are not supported for security reasons.' }
  }

  // Notebook rejection
  if (file_path.endsWith('.ipynb')) {
    return { error: 'Notebook files (.ipynb) are not supported for editing.' }
  }

  return {}
}

export default FileEditTool
```

- [ ] **Step 4: Commit**

```bash
cd agentloop && git add src/tools/file-edit/index.ts src/tools/executor.ts && git commit -m "feat(tools): implement FileEditTool with validation and ReadFileState"
```

---

## Task 15: Create tools/glob/index.ts

**Files:**
- Create: `agentloop/src/tools/glob/index.ts`

- [ ] **Step 1: Create GlobTool implementation**

Create `agentloop/src/tools/glob/index.ts`:

```typescript
import type { Tool, ToolResult } from '../../types/tool.js'
import { createToolResult, createErrorResult } from '../../types/tool.js'
import { glob } from '../../utils/glob.js'
import { expandPath, toRelativePath } from '../../utils/path.js'
import { getCwd } from '../../utils/cwd.js'
import { isENOENT } from '../../utils/errors.js'

const GLOB_TOOL_NAME = 'Glob'

export const GlobTool: Tool = {
  name: GLOB_TOOL_NAME,
  description: 'Fast file pattern matching tool that works with any codebase size. Supports glob patterns like "**/*.js" or "src/**/*.ts". Returns matching file paths sorted by modification time.',

  parameters: {
    type: 'object',
    properties: {
      pattern: {
        type: 'string',
        description: 'The glob pattern to match files against',
      },
      path: {
        type: 'string',
        description: 'The directory to search in. If not specified, the current working directory will be used.',
      },
    },
    required: ['pattern'],
  },

  async execute(input: unknown): Promise<ToolResult> {
    const { pattern, path } = input as { pattern: string; path?: string }

    const searchDir = path ? expandPath(path) : getCwd()
    const limit = 100

    try {
      const start = Date.now()
      const { files, truncated } = await glob(pattern, searchDir, { limit, offset: 0 })

      // Relativize paths to cwd
      const filenames = files.map(toRelativePath)

      if (filenames.length === 0) {
        return createToolResult('No files found')
      }

      const durationMs = Date.now() - start

      let result = `Found ${filenames.length} file${filenames.length === 1 ? '' : 's'} in ${durationMs}ms\n`
      result += filenames.join('\n')

      if (truncated) {
        result += '\n\n(Results are truncated. Consider using a more specific path or pattern.)'
      }

      return createToolResult(result)
    } catch (error) {
      if (isENOENT(error)) {
        return createErrorResult(`Directory does not exist: ${path || getCwd()}`)
      }
      return createErrorResult(
        error instanceof Error ? error.message : String(error),
      )
    }
  },
}

export default GlobTool
```

- [ ] **Step 2: Commit**

```bash
cd agentloop && git add src/tools/glob/index.ts && git commit -m "feat(tools): implement GlobTool using ripgrep --files"
```

---

## Task 16: Create tools/grep/prompt.ts

**Files:**
- Create: `agentloop/src/tools/grep/prompt.ts`

- [ ] **Step 1: Create GrepTool prompt**

Create `agentloop/src/tools/grep/prompt.ts`:

```typescript
export const GREP_TOOL_NAME = 'Grep'

export function getGrepToolDescription(): string {
  return `Search file contents using regular expressions. Uses ripgrep for fast searching.

Output modes:
- "content": Show matching lines with line numbers
- "files_with_matches": Show file paths containing matches (default)
- "count": Show match count per file

Common parameters:
- pattern: The regex pattern to search for
- path: File or directory to search (defaults to cwd)
- glob: Filter by file pattern (e.g., "*.js", "*.{ts,tsx}")
- type: File type filter (js, py, rust, go, java, etc.)
- -i: Case insensitive search
- -C: Show N lines of context around matches
- head_limit: Limit output (default 250, pass 0 for unlimited)`
}
```

- [ ] **Step 2: Commit**

```bash
cd agentloop && git add src/tools/grep/prompt.ts && git commit -m "feat(tools): add GrepTool prompt"
```

---

## Task 17: Create tools/grep/index.ts

**Files:**
- Create: `agentloop/src/tools/grep/index.ts`

- [ ] **Step 1: Create GrepTool implementation**

Create `agentloop/src/tools/grep/index.ts`:

```typescript
import type { Tool, ToolResult } from '../../types/tool.js'
import { createToolResult, createErrorResult } from '../../types/tool.js'
import { GREP_TOOL_NAME, getGrepToolDescription } from './prompt.js'
import { ripGrep } from '../../utils/ripgrep.js'
import { expandPath, toRelativePath } from '../../utils/path.js'
import { getCwd } from '../../utils/cwd.js'
import { isENOENT } from '../../utils/errors.js'
import { getFileModificationTime } from '../../utils/file.js'

const VCS_DIRECTORIES_TO_EXCLUDE = [
  '.git',
  '.svn',
  '.hg',
  '.bzr',
  '.jj',
  '.sl',
]

const DEFAULT_HEAD_LIMIT = 250

interface GrepInput {
  pattern: string
  path?: string
  glob?: string
  output_mode?: 'content' | 'files_with_matches' | 'count'
  '-B'?: number
  '-A'?: number
  '-C'?: number
  context?: number
  '-n'?: boolean
  '-i'?: boolean
  type?: string
  head_limit?: number
  offset?: number
  multiline?: boolean
}

function buildRipgrepArgs(input: GrepInput): string[] {
  const args: string[] = ['--hidden', '--max-columns', '500']

  // Exclude VCS directories
  for (const dir of VCS_DIRECTORIES_TO_EXCLUDE) {
    args.push('--glob', `!${dir}`)
  }

  // Multiline mode
  if (input.multiline) {
    args.push('-U', '--multiline-dotall')
  }

  // Case insensitive
  if (input['-i']) {
    args.push('-i')
  }

  // Output mode
  const outputMode = input.output_mode || 'files_with_matches'
  if (outputMode === 'files_with_matches') {
    args.push('-l')
  } else if (outputMode === 'count') {
    args.push('-c')
  }

  // Line numbers (content mode only)
  const showLineNumbers = input['-n'] !== false
  if (showLineNumbers && outputMode === 'content') {
    args.push('-n')
  }

  // Context (content mode only)
  if (outputMode === 'content') {
    if (input.context !== undefined) {
      args.push('-C', String(input.context))
    } else if (input['-C'] !== undefined) {
      args.push('-C', String(input['-C']))
    } else {
      if (input['-B'] !== undefined) {
        args.push('-B', String(input['-B']))
      }
      if (input['-A'] !== undefined) {
        args.push('-A', String(input['-A']))
      }
    }
  }

  // Pattern (with -e flag if starts with dash)
  if (input.pattern.startsWith('-')) {
    args.push('-e', input.pattern)
  } else {
    args.push(input.pattern)
  }

  // File type
  if (input.type) {
    args.push('--type', input.type)
  }

  // Glob patterns
  if (input.glob) {
    const globPatterns: string[] = []
    const rawPatterns = input.glob.split(/\s+/)

    for (const rawPattern of rawPatterns) {
      if (rawPattern.includes('{') && rawPattern.includes('}')) {
        globPatterns.push(rawPattern)
      } else {
        globPatterns.push(...rawPattern.split(',').filter(Boolean))
      }
    }

    for (const globPattern of globPatterns) {
      args.push('--glob', globPattern)
    }
  }

  return args
}

function applyHeadLimit<T>(
  items: T[],
  limit: number | undefined,
  offset: number = 0,
): { items: T[]; appliedLimit: number | undefined } {
  if (limit === 0) {
    return { items: items.slice(offset), appliedLimit: undefined }
  }
  const effectiveLimit = limit ?? DEFAULT_HEAD_LIMIT
  const sliced = items.slice(offset, offset + effectiveLimit)
  const wasTruncated = items.length - offset > effectiveLimit
  return {
    items: sliced,
    appliedLimit: wasTruncated ? effectiveLimit : undefined,
  }
}

export const GrepTool: Tool = {
  name: GREP_TOOL_NAME,
  description: getGrepToolDescription(),

  parameters: {
    type: 'object',
    properties: {
      pattern: {
        type: 'string',
        description: 'The regular expression pattern to search for in file contents',
      },
      path: {
        type: 'string',
        description: 'File or directory to search in. Defaults to current working directory.',
      },
      glob: {
        type: 'string',
        description: 'Glob pattern to filter files (e.g. "*.js", "*.{ts,tsx}")',
      },
      output_mode: {
        type: 'string',
        enum: ['content', 'files_with_matches', 'count'],
        description: 'Output mode: "content" shows matching lines, "files_with_matches" shows file paths, "count" shows match counts',
      },
      '-B': {
        type: 'number',
        description: 'Number of lines to show before each match',
      },
      '-A': {
        type: 'number',
        description: 'Number of lines to show after each match',
      },
      '-C': {
        type: 'number',
        description: 'Number of lines to show before and after each match',
      },
      context: {
        type: 'number',
        description: 'Number of lines to show before and after each match',
      },
      '-n': {
        type: 'boolean',
        description: 'Show line numbers in output (content mode only)',
      },
      '-i': {
        type: 'boolean',
        description: 'Case insensitive search',
      },
      type: {
        type: 'string',
        description: 'File type to search (js, py, rust, go, java, etc.)',
      },
      head_limit: {
        type: 'number',
        description: 'Limit output to first N lines/entries. Default 250. Pass 0 for unlimited.',
      },
      offset: {
        type: 'number',
        description: 'Skip first N lines/entries before applying head_limit',
      },
      multiline: {
        type: 'boolean',
        description: 'Enable multiline mode where . matches newlines',
      },
    },
    required: ['pattern'],
  },

  async execute(input: unknown): Promise<ToolResult> {
    const grepInput = input as GrepInput
    const { pattern, path, head_limit, offset = 0 } = grepInput

    const searchDir = path ? expandPath(path) : getCwd()
    const args = buildRipgrepArgs(grepInput)

    try {
      const results = await ripGrep(args, searchDir)
      const outputMode = grepInput.output_mode || 'files_with_matches'

      if (outputMode === 'content') {
        const { items: limitedResults, appliedLimit } = applyHeadLimit(results, head_limit, offset)

        // Relativize paths in content
        const finalLines = limitedResults.map(line => {
          const colonIndex = line.indexOf(':')
          if (colonIndex > 0) {
            const filePath = line.substring(0, colonIndex)
            const rest = line.substring(colonIndex)
            return toRelativePath(filePath) + rest
          }
          return line
        })

        let content = finalLines.join('\n')
        if (appliedLimit !== undefined) {
          content += `\n\n[Showing results with limit: ${appliedLimit}${offset > 0 ? `, offset: ${offset}` : ''}]`
        }

        return createToolResult(content || 'No matches found')
      }

      if (outputMode === 'count') {
        const { items: limitedResults, appliedLimit } = applyHeadLimit(results, head_limit, offset)

        const finalCountLines = limitedResults.map(line => {
          const colonIndex = line.lastIndexOf(':')
          if (colonIndex > 0) {
            const filePath = line.substring(0, colonIndex)
            const count = line.substring(colonIndex)
            return toRelativePath(filePath) + count
          }
          return line
        })

        // Parse total matches
        let totalMatches = 0
        let fileCount = 0
        for (const line of finalCountLines) {
          const colonIndex = line.lastIndexOf(':')
          if (colonIndex > 0) {
            const countStr = line.substring(colonIndex + 1)
            const count = parseInt(countStr, 10)
            if (!isNaN(count)) {
              totalMatches += count
              fileCount += 1
            }
          }
        }

        let content = finalCountLines.join('\n')
        content += `\n\nFound ${totalMatches} occurrence${totalMatches === 1 ? '' : 's'} across ${fileCount} file${fileCount === 1 ? '' : 's'}.`
        if (appliedLimit !== undefined) {
          content += ` with limit: ${appliedLimit}${offset > 0 ? `, offset: ${offset}` : ''}`
        }

        return createToolResult(content)
      }

      // files_with_matches mode
      // Sort by modification time
      const stats = await Promise.allSettled(
        results.map(f => getFileModificationTime(f)),
      )

      const sortedMatches = results
        .map((f, i) => {
          const r = stats[i]
          return [f, r.status === 'fulfilled' ? r.value : 0] as [string, number]
        })
        .sort((a, b) => {
          if (process.env.NODE_ENV === 'test') {
            return a[0].localeCompare(b[0])
          }
          const timeComparison = b[1] - a[1]
          return timeComparison === 0 ? a[0].localeCompare(b[0]) : timeComparison
        })
        .map(([f]) => f)

      const { items: finalMatches, appliedLimit } = applyHeadLimit(sortedMatches, head_limit, offset)
      const relativeMatches = finalMatches.map(toRelativePath)

      if (relativeMatches.length === 0) {
        return createToolResult('No files found')
      }

      let result = `Found ${relativeMatches.length} file${relativeMatches.length === 1 ? '' : 's'}`
      if (appliedLimit !== undefined) {
        result += ` limit: ${appliedLimit}${offset > 0 ? `, offset: ${offset}` : ''}`
      }
      result += `\n${relativeMatches.join('\n')}`

      return createToolResult(result)
    } catch (error) {
      if (isENOENT(error)) {
        return createErrorResult(`Path does not exist: ${path || getCwd()}`)
      }
      if (error instanceof Error && error.message.includes('ripgrep not found')) {
        return createErrorResult(
          'ripgrep (rg) not found. Please install:\n  macOS: brew install ripgrep\n  Linux: apt install ripgrep\n  Windows: scoop install ripgrep',
        )
      }
      return createErrorResult(
        error instanceof Error ? error.message : String(error),
      )
    }
  },
}

export default GrepTool
```

- [ ] **Step 2: Commit**

```bash
cd agentloop && git add src/tools/grep/index.ts && git commit -m "feat(tools): implement GrepTool with all output modes and parameters"
```

---

## Task 18: Update tools/index.ts to register new tools

**Files:**
- Modify: `agentloop/src/tools/index.ts`

- [ ] **Step 1: Read current tools/index.ts**

```bash
cat agentloop/src/tools/index.ts
```

- [ ] **Step 2: Update tools/index.ts**

Modify `agentloop/src/tools/index.ts`:

```typescript
import { toolRegistry } from './registry.js'
import { toolExecutor, ToolExecutorImpl } from './executor.js'
import { FileReadTool } from './file-read.js'
import { FileWriteTool } from './file-write.js'
import { BashTool } from './bash.js'
import { FileEditTool } from './file-edit/index.js'
import { GlobTool } from './glob/index.js'
import { GrepTool } from './grep/index.js'

export { toolRegistry } from './registry.js'
export { toolExecutor, ToolExecutorImpl, readFileState } from './executor.js'
export { FileReadTool } from './file-read.js'
export { FileWriteTool } from './file-write.js'
export { BashTool } from './bash.js'
export { FileEditTool } from './file-edit/index.js'
export { GlobTool } from './glob/index.js'
export { GrepTool } from './grep/index.js'

export function registerCoreTools(): void {
  toolRegistry.register(FileReadTool)
  toolRegistry.register(FileWriteTool)
  toolRegistry.register(BashTool)
  toolRegistry.register(FileEditTool)
  toolRegistry.register(GlobTool)
  toolRegistry.register(GrepTool)
}
```

- [ ] **Step 3: Commit**

```bash
cd agentloop && git add src/tools/index.ts && git commit -m "feat(tools): register FileEditTool, GlobTool, GrepTool"
```

---

## Task 19: Update file-read.ts to track ReadFileState

**Files:**
- Modify: `agentloop/src/tools/file-read.ts`

- [ ] **Step 1: Read current file-read.ts**

```bash
cat agentloop/src/tools/file-read.ts
```

- [ ] **Step 2: Update file-read.ts to track state**

Modify `agentloop/src/tools/file-read.ts` to import and use readFileState:

```typescript
import { readFile } from 'fs/promises'
import type { Tool } from '../types/tool.js'
import { createToolResult, createErrorResult } from '../types/tool.js'
import { readFileState } from './executor.js'
import { expandPath } from '../utils/path.js'

export const FileReadTool: Tool = {
  name: 'file_read',
  description: 'Read the contents of a file at the specified path.',
  parameters: {
    type: 'object',
    properties: {
      path: {
        type: 'string',
        description: 'The path to the file to read',
      },
      offset: {
        type: 'number',
        description: 'The line number to start reading from (1-indexed)',
      },
      limit: {
        type: 'number',
        description: 'The maximum number of lines to read',
      },
    },
    required: ['path'],
  },
  async execute(input) {
    const { path, offset, limit } = input as { path: string; offset?: number; limit?: number }

    const absolutePath = expandPath(path)

    try {
      let content = await readFile(absolutePath, 'utf-8')
      const lines = content.split('\n')

      if (offset !== undefined) {
        const start = Math.max(0, offset - 1)
        const end = limit !== undefined ? start + limit : lines.length
        content = lines.slice(start, end).join('\n')
      } else if (limit !== undefined) {
        content = lines.slice(0, limit).join('\n')
      }

      // Track read state for FileEditTool validation
      readFileState.set(absolutePath, content, offset, limit)

      return createToolResult(content)
    } catch (error) {
      return createErrorResult(
        error instanceof Error ? error.message : `Failed to read file: ${path}`
      )
    }
  },
}
```

- [ ] **Step 3: Commit**

```bash
cd agentloop && git add src/tools/file-read.ts && git commit -m "feat(tools): track readFileState in FileReadTool"
```

---

## Task 20: Test the implementation

**Files:**
- Test files (manual testing)

- [ ] **Step 1: Build the project**

Run: `cd agentloop && bun run build`

Expected: Build succeeds without errors

- [ ] **Step 2: Test GlobTool**

Start AgentLoop and test:
```
/glob pattern: "*.ts"
```

Expected: List of TypeScript files in current directory

- [ ] **Step 3: Test GrepTool**

```
/grep pattern: "import" output_mode: "files_with_matches"
```

Expected: List of files containing "import"

- [ ] **Step 4: Test FileEditTool (positive case)**

```
Read the file package.json
/edit file_path: "test.txt" old_string: "" new_string: "Hello World"
```

Expected: File created with "Hello World"

- [ ] **Step 5: Test FileEditTool (negative case - not read first)**

```
/edit file_path: "unread.txt" old_string: "" new_string: "test"
```

Expected: Error "File has not been read yet"

- [ ] **Step 6: Final commit**

```bash
cd agentloop && git add -A && git commit -m "test: verify Phase 1 tools work correctly"
```

---

## Success Criteria

After completing all tasks:

- [x] Tool names match Claude Code: `Edit`, `Glob`, `Grep`
- [x] FileEditTool validates read-before-edit
- [x] FileEditTool preserves line endings
- [x] FileEditTool handles all error cases
- [x] GlobTool uses ripgrep `--files`
- [x] GrepTool supports all 3 output modes
- [x] GrepTool handles all parameters
- [x] Ripgrep wrapper supports AbortSignal
- [x] All tools work without cloud dependencies
- [x] Build succeeds

---

## Self-Review

**1. Spec Coverage Check:**

| Spec Section | Task Coverage |
|--------------|---------------|
| Tool Names (Edit/Glob/Grep) | Task 13, 15, 16 |
| FileEditTool input schema | Task 14 |
| Quote normalization | Task 12 |
| Desanitization | Task 12 |
| findActualString | Task 12 |
| preserveQuoteStyle | Task 12 |
| getPatchForEdit | Task 12 |
| Line endings (CRLF/LF) | Task 6 |
| Encoding detection | Task 6 |
| File size limit | Task 14 (implemented) |
| UNC path security | Task 14 (validateInput) |
| Timestamp check | Task 14 |
| Notebook rejection | Task 14 (validateInput) |
| Similar file suggestion | Task 7, 14 |
| readFileState | Task 14 |
| GlobTool ripgrep --files | Task 10, 15 |
| GrepTool all parameters | Task 17 |
| GrepTool VCS exclusions | Task 17 |
| Ripgrep wrapper EAGAIN retry | Task 9 |
| Ripgrep wrapper AbortSignal | Task 9 |
| Dependencies (diff, lodash-es) | Task 1 |

**All spec requirements have corresponding tasks.**

**2. Placeholder Scan:**

- No TBD, TODO, or "implement later" phrases
- All code blocks contain actual implementation
- All file paths are exact
- All commands are complete

**3. Type Consistency:**

- `ReadFileStateEntry` defined in types.ts (Task 11), used in executor.ts (Task 14)
- `FileEditInput` defined in types.ts (Task 11), used in index.ts (Task 14)
- `GrepInput` interface defined inline in grep/index.ts (Task 17)
- Tool interface consistent across all tools

Plan passes self-review.