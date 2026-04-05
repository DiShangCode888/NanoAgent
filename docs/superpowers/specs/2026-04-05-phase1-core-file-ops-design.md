# Phase 1: Core File Operations Tools Design

**Date**: 2026-04-05
**Status**: Draft
**Tools**: FileEditTool, GlobTool, GrepTool

---

## Overview

Implement Phase 1 of Claude Code tool replication: three core file operation tools that enable basic coding workflows.

**Strategy**: Direct copy of Claude Code implementation code, with type adaptation to AgentLoop's Tool interface. Strip cloud-dependent features (permissions, telemetry, LSP, VSCode SDK). Only adapt architecture when unavoidable.

---

## Tool Interface

AgentLoop uses a simplified Tool interface compared to Claude Code:

```typescript
interface Tool {
  name: string
  description: string
  parameters: JSONSchema7
  execute(input: unknown): Promise<ToolResult>
}

interface ToolResult {
  content: string
  is_error?: boolean
}
```

**Key differences from Claude Code:**
- No `buildTool()` wrapper with Zod schemas
- No permission system
- No state tracking (readFileState)
- No UI render functions
- No telemetry hooks

---

## FileEditTool

### Purpose

Perform exact string replacement in files. Supports single replacement or replace-all mode.

### File Structure

```
agentloop/src/tools/
├── file-edit/
│   ├── index.ts       # Tool definition (AgentLoop interface)
│   ├── utils.ts       # String matching and patch logic (from Claude Code)
│   └── types.ts       # Simplified type definitions
```

### Input Schema

```typescript
{
  type: 'object',
  properties: {
    file_path: {
      type: 'string',
      description: 'The absolute path to the file to modify'
    },
    old_string: {
      type: 'string',
      description: 'The text to replace'
    },
    new_string: {
      type: 'string',
      description: 'The text to replace it with (must be different from old_string)'
    },
    replace_all: {
      type: 'boolean',
      default: false,
      description: 'Replace all occurrences of old_string (default false)'
    }
  },
  required: ['file_path', 'old_string', 'new_string']
}
```

### Output Schema

```typescript
{
  type: 'object',
  properties: {
    filePath: { type: 'string' },
    oldString: { type: 'string' },
    newString: { type: 'string' },
    originalFile: { type: 'string' },
    structuredPatch: { type: 'array' },  // Diff hunks
    replaceAll: { type: 'boolean' }
  }
}
```

### Implementation Details

#### Copy from Claude Code (utils.ts)

| Function | Purpose | Keep |
|----------|---------|------|
| `normalizeQuotes()` | Convert curly quotes to straight | Yes |
| `findActualString()` | Find string with quote normalization | Yes |
| `preserveQuoteStyle()` | Preserve file's quote style in new_string | Yes |
| `stripTrailingWhitespace()` | Clean trailing whitespace | Yes |
| `getPatchForEdit()` | Generate diff patch | Yes |
| `applyEditToFile()` | Apply edit to content | Yes |

#### Strip from Claude Code

| Feature | Reason |
|---------|--------|
| Permission checks | AgentLoop has no permission system |
| LSP notifications | No LSP integration |
| VSCode SDK | No VSCode integration |
| Telemetry | No data collection |
| TeamMemory secrets check | No team memory system |
| Skills directory discovery | No skills system |
| FileHistory backup | No file history system |
| `readFileState` tracking | No state tracking system |

#### Atomic Write Implementation

**Requirement**: Prevent file corruption during crashes (Ctrl+C, process kill).

```typescript
export async function atomicWriteFile(
  filePath: string,
  content: string,
  encoding: BufferEncoding = 'utf8'
): Promise<void> {
  const tempFile = join(dirname(filePath), `.tmp-${randomUUID()}`)
  
  try {
    // Preserve original file permissions if exists
    let mode: number | undefined
    try {
      const stats = await stat(filePath)
      mode = stats.mode & 0o777
    } catch {
      // File doesn't exist, use default permissions
    }
    
    await writeFile(tempFile, content, { encoding, mode })
    await rename(tempFile, filePath)  // Atomic overwrite
  } catch (error) {
    // Cleanup temp file on failure
    try { await unlink(tempFile) } catch {}
    throw error
  }
}
```

#### Encoding

Force UTF-8 encoding for all file operations to prevent encoding issues with C++/CUDA source files.

### Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| `diff` | latest | Patch generation (`createPatch`, `structuredPatch`) |

### Error Handling

| Error Case | Message |
|------------|---------|
| File doesn't exist | `File does not exist: {path}` |
| old_string not found | `String to replace not found in file: {old_string}` |
| Multiple matches without replace_all | `Found {n} matches, but replace_all is false` |
| old_string == new_string | `No changes: old_string and new_string are identical` |
| File too large (>1GB) | `File too large to edit` |

---

## GlobTool

### Purpose

Find files matching glob patterns in a directory.

### File Structure

```
agentloop/src/tools/
├── glob/
│   ├── index.ts       # Tool definition
│   └── utils.ts       # Implementation (abstracted for future replacement)
```

### Input Schema

```typescript
{
  type: 'object',
  properties: {
    pattern: {
      type: 'string',
      description: 'The glob pattern to match files against'
    },
    path: {
      type: 'string',
      description: 'The directory to search in. Defaults to current working directory.'
    }
  },
  required: ['pattern']
}
```

### Output Schema

```typescript
{
  type: 'object',
  properties: {
    filenames: {
      type: 'array',
      items: { type: 'string' },
      description: 'Array of file paths that match the pattern'
    },
    numFiles: {
      type: 'number',
      description: 'Total number of files found'
    },
    truncated: {
      type: 'boolean',
      description: 'Whether results were truncated (limited to 100 files)'
    }
  }
}
```

### Implementation Strategy

**Current**: Use npm `glob` package (v11.0.0, already installed).

**Architecture**: Abstract implementation in `utils.ts` for future replacement possibility.

```typescript
// glob/utils.ts
export async function globExecute(input: GlobInput): Promise<ToolResult> {
  const { pattern, path = process.cwd() } = input
  const limit = 100  // Prevent OOM
  
  const files = await globAsync(pattern, {
    cwd: path,
    absolute: true,
    nodir: true,
    ignore: DEFAULT_IGNORE_PATTERNS
  })
  
  // Sort by modification time (most recent first)
  const sortedFiles = await sortByMtime(files)
  
  const truncated = sortedFiles.length > limit
  const resultFiles = sortedFiles.slice(0, limit)
  
  return {
    content: formatGlobOutput(resultFiles, truncated)
  }
}
```

**Future replacement path**: If performance becomes bottleneck on large repos, replace `globExecute` with ripgrep-based implementation (`rg --files`) without changing `index.ts`.

### Dependencies

| Package | Version | Status |
|---------|---------|--------|
| `glob` | 11.0.0 | Already installed |

---

## GrepTool

### Purpose

Search file contents using regular expressions via ripgrep.

### File Structure

```
agentloop/src/tools/
├── grep/
│   ├── index.ts       # Tool definition
│   ├── ripgrep.ts     # Ripgrep wrapper (simplified from Claude Code)
│   └── utils.ts       # Argument building and output formatting
```

### Input Schema

```typescript
{
  type: 'object',
  properties: {
    pattern: {
      type: 'string',
      description: 'The regular expression pattern to search for'
    },
    path: {
      type: 'string',
      description: 'File or directory to search in. Defaults to cwd.'
    },
    output_mode: {
      type: 'string',
      enum: ['content', 'files_with_matches', 'count'],
      default: 'files_with_matches',
      description: 'Output mode'
    },
    '-i': {
      type: 'boolean',
      description: 'Case insensitive search'
    },
    '-n': {
      type: 'boolean',
      default: true,
      description: 'Show line numbers (content mode only)'
    },
    '-A': {
      type: 'number',
      description: 'Lines after match (content mode)'
    },
    '-B': {
      type: 'number',
      description: 'Lines before match (content mode)'
    },
    '-C': {
      type: 'number',
      description: 'Context lines around match'
    },
    head_limit: {
      type: 'number',
      default: 250,
      description: 'Limit output lines. 0 = unlimited.'
    },
    offset: {
      type: 'number',
      default: 0,
      description: 'Skip first N results'
    },
    multiline: {
      type: 'boolean',
      description: 'Enable multiline mode (. matches newlines)'
    }
  },
  required: ['pattern']
}
```

### Output Schema

```typescript
{
  type: 'object',
  properties: {
    mode: { type: 'string', enum: ['content', 'files_with_matches', 'count'] },
    numFiles: { type: 'number' },
    filenames: { type: 'array', items: { type: 'string' } },
    content: { type: 'string' },
    numLines: { type: 'number' },
    numMatches: { type: 'number' },
    appliedLimit: { type: 'number' },
    appliedOffset: { type: 'number' }
  }
}
```

### Implementation Details

#### Ripgrep Wrapper (ripgrep.ts)

Simplified version from Claude Code, removing:
- Bundled/embedded mode support
- macOS codesign logic
- Telemetry hooks
- EAGAIN retry logic (optional enhancement later)

```typescript
import { execFile } from 'child_process'
import { promisify } from 'util'

const execAsync = promisify(execFile)

const MAX_BUFFER = 20_000_000  // 20MB
const DEFAULT_TIMEOUT = 20_000  // 20 seconds

export class RipgrepTimeoutError extends Error {
  constructor(message: string, public partialResults: string[]) {
    super(message)
    this.name = 'RipgrepTimeoutError'
  }
}

export async function ripGrep(
  args: string[],
  target: string,
  timeout = DEFAULT_TIMEOUT
): Promise<string[]> {
  try {
    const { stdout } = await execAsync('rg', [...args, target], {
      maxBuffer: MAX_BUFFER,
      timeout
    })
    return stdout.trim().split('\n').filter(Boolean)
  } catch (error: any) {
    // Exit code 1 = no matches (success)
    if (error.code === 1) return []
    
    // Timeout
    if (error.signal === 'SIGTERM' || error.signal === 'SIGKILL') {
      const partial = error.stdout?.trim().split('\n').filter(Boolean) || []
      if (partial.length === 0) {
        throw new RipgrepTimeoutError(
          `Search timed out after ${timeout / 1000}s`,
          partial
        )
      }
      return partial.slice(0, -1)  // Drop potentially incomplete last line
    }
    
    throw error
  }
}
```

#### Security: Argument Injection Prevention

```typescript
// grep/utils.ts
function buildRipgrepArgs(input: GrepInput): string[] {
  const args: string[] = []
  
  // Pattern handling: prevent injection
  if (input.pattern.startsWith('-')) {
    args.push('-e', input.pattern)  // Use -e flag for patterns starting with dash
  } else {
    args.push(input.pattern)
  }
  
  // ... rest of args
  return args
}
```

#### Default Ignore Patterns

```typescript
const DEFAULT_IGNORE_DIRS = [
  '.git',
  '.svn',
  '.hg',
  '.bzr',
  'node_modules',
  'build',
  'dist',
  'target',
  '.cache'
]

function buildRipgrepArgs(input: GrepInput): string[] {
  const args = ['--hidden', '--smart-case', '--max-columns', '500']
  
  // Default exclusions
  for (const dir of DEFAULT_IGNORE_DIRS) {
    args.push('--glob', `!${dir}`)
  }
  
  // ... output mode, context, etc.
  return args
}
```

#### Output Formatting

Three modes:
1. **content**: Raw matching lines with line numbers
2. **files_with_matches**: List of file paths (sorted by mtime)
3. **count**: Match count per file

Apply head_limit/offset pagination across all modes.

### System Dependencies

| Dependency | Installation |
|------------|--------------|
| ripgrep (`rg`) | System package: `brew install ripgrep` (macOS), `apt install ripgrep` (Linux), `scoop install ripgrep` (Windows) |

**Error handling**: If `rg` not found, return error message suggesting installation.

---

## Common Utilities

### Path Utilities

Create `agentloop/src/utils/path.ts` (or extend existing):

```typescript
export function expandPath(path: string): string {
  // Handle ~ expansion
  if (path.startsWith('~')) {
    return join(homedir(), path.slice(1))
  }
  return isAbsolute(path) ? path : resolve(process.cwd(), path)
}

export function toRelativePath(absolutePath: string): string {
  const cwd = process.cwd()
  if (absolutePath.startsWith(cwd)) {
    return absolutePath.slice(cwd.length + 1)
  }
  return absolutePath
}
```

### File Utilities

Create `agentloop/src/utils/file.ts`:

```typescript
export async function getFileModificationTime(path: string): number {
  try {
    const stats = await stat(path)
    return stats.mtimeMs
  } catch {
    return 0
  }
}

export async function sortByMtime(files: string[]): Promise<string[]> {
  const withMtime = await Promise.all(
    files.map(async f => [f, await getFileModificationTime(f)] as [string, number])
  )
  return withMtime
    .sort((a, b) => b[1] - a[1])  // Most recent first
    .map(([f]) => f)
}
```

---

## Error Handling Strategy

| Error Type | Handling |
|------------|----------|
| File not found | Return error message with suggestion (cwd hint) |
| Permission denied | Return error message, suggest checking permissions |
| Ripgrep not installed | Return error message with installation instructions |
| Timeout | Return partial results or timeout error |
| Invalid input | Validate in execute(), return error before processing |

---

## Testing Strategy

### Unit Tests

Each tool should have corresponding test file:

```
agentloop/src/tools/
├── file-edit/
│   └── __tests__/index.test.ts
├── glob/
│   └── __tests__/index.test.ts
├── grep/
│   └── __tests__/index.test.ts
```

### Test Cases

**FileEditTool:**
- Replace single occurrence
- Replace all occurrences
- Handle curly quotes
- File doesn't exist error
- String not found error
- Multiple matches without replace_all error
- Atomic write recovery (simulate crash)

**GlobTool:**
- Simple pattern match
- Recursive pattern
- Path doesn't exist error
- Result truncation
- Sort by mtime

**GrepTool:**
- Search in files_with_matches mode
- Search in content mode with line numbers
- Search with context (-A/-B/-C)
- Case insensitive search
- Pagination (head_limit/offset)
- Pattern injection safety
- Ripgrep timeout handling

---

## Integration Points

### Tool Registration

Update `agentloop/src/tools/index.ts`:

```typescript
import { FileReadTool } from './file-read.js'
import { FileWriteTool } from './file-write.js'
import { BashTool } from './bash.js'
import { FileEditTool } from './file-edit/index.js'
import { GlobTool } from './glob/index.js'
import { GrepTool } from './grep/index.js'

export function registerCoreTools(): void {
  toolRegistry.register(FileReadTool)
  toolRegistry.register(FileWriteTool)
  toolRegistry.register(BashTool)
  toolRegistry.register(FileEditTool)
  toolRegistry.register(GlobTool)
  toolRegistry.register(GrepTool)
}
```

### Provider Adapter

Existing adapters (`openai.ts`, `anthropic.ts`) already pass tool definitions to API. No changes needed.

---

## Documentation

### README Update

Add tool documentation to AgentLoop README:

```markdown
## Tools

AgentLoop provides the following tools:

| Tool | Description |
|------|-------------|
| file_read | Read file contents |
| file_write | Write new file or overwrite existing |
| file_edit | Edit file by replacing exact strings |
| bash | Execute shell commands |
| glob | Find files matching pattern |
| grep | Search file contents with regex |

### System Requirements

- **ripgrep**: Required for `grep` tool. Install via:
  - macOS: `brew install ripgrep`
  - Linux: `apt install ripgrep` or `yum install ripgrep`
  - Windows: `scoop install ripgrep` or `choco install ripgrep`
```

---

## Risks and Mitigations

| Risk | Mitigation |
|------|------------|
| Ripgrep not installed | Graceful error with installation instructions |
| Large file edit OOM | 1GB file size limit |
| File corruption during write | Atomic write with temp file |
| Pattern injection | -e flag for dash-prefixed patterns |
| Search timeout | Configurable timeout, partial results on failure |

---

## Dependencies Summary

### New npm Packages

| Package | Purpose |
|---------|---------|
| `diff` | FileEditTool patch generation |

### System Dependencies

| Dependency | Purpose | Required |
|------------|---------|----------|
| ripgrep (`rg`) | GrepTool search engine | Yes (for grep tool) |

### Existing Packages (Reuse)

| Package | Purpose |
|---------|---------|
| `glob` | GlobTool implementation |

---

## Implementation Order

1. Add `diff` npm dependency
2. Create `src/utils/path.ts` and `src/utils/file.ts`
3. Implement `FileEditTool` (most complex, core utility)
4. Implement `GlobTool` (simplest, npm package ready)
5. Implement `GrepTool` (ripgrep wrapper)
6. Update `tools/index.ts` registration
7. Add unit tests
8. Update README

---

## Success Criteria

After Phase 1 completion:

- FileEditTool handles exact string replacement with atomic write
- GlobTool finds files by pattern with mtime sorting
- GrepTool searches content with all three output modes
- All tools return proper error messages
- Tests pass for all tools
- README documents tools and ripgrep requirement