# Phase 1: Core File Operations Tools Design

**Date**: 2026-04-05
**Status**: Revised Draft
**Tools**: FileEditTool, GlobTool, GrepTool

---

## Design Principle

**Direct copy Claude Code implementation code**, only adapt types to AgentLoop's Tool interface. Strip cloud-dependent services (permissions, telemetry, LSP, VSCode SDK, TeamMemory, Skills). Keep all core logic, validation, error handling unchanged.

---

## Tool Names (from Claude Code constants.ts)

| Tool | Name | Source |
|------|------|--------|
| FileEditTool | `Edit` | `FILE_EDIT_TOOL_NAME = 'Edit'` |
| GlobTool | `Glob` | `GLOB_TOOL_NAME = 'Glob'` |
| GrepTool | `Grep` | `GREP_TOOL_NAME = 'Grep'` |

**Critical**: Use exact names from constants.ts, otherwise model tool calls will fail.

---

## Tool Interface

AgentLoop's simplified interface:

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

---

## FileEditTool

### Files to Copy from Claude Code

| Source File | Target | Copy Strategy |
|-------------|--------|---------------|
| `tools/FileEditTool/FileEditTool.ts` | `file-edit/index.ts` | Copy core logic, strip imports |
| `tools/FileEditTool/utils.ts` | `file-edit/utils.ts` | Direct copy |
| `tools/FileEditTool/types.ts` | `file-edit/types.ts` | Direct copy |
| `tools/FileEditTool/prompt.ts` | `file-edit/prompt.ts` | Direct copy |
| `utils/fileRead.ts` | `utils/fileRead.ts` | Direct copy |
| `utils/diff.ts` | `utils/diff.ts` | Direct copy (strip telemetry) |
| `utils/file.ts` (partial) | `utils/file.ts` | Copy: `findSimilarFile`, `suggestPathUnderCwd`, `getFileModificationTime`, `writeTextContent`, `convertLeadingTabsToSpaces`, `addLineNumbers` |

### Input Schema (from types.ts)

```typescript
{
  file_path: { type: 'string', description: 'The absolute path to the file to modify' },
  old_string: { type: 'string', description: 'The text to replace' },
  new_string: { type: 'string', description: 'The text to replace it with' },
  replace_all: { type: 'boolean', default: false, description: 'Replace all occurrences' }
}
```

### Core Features to Keep

| Feature | Source Location | Purpose |
|---------|-----------------|---------|
| **Quote normalization** | `utils.ts:31-37` | Handle curly quotes (`'`→`'`, `"`→`"`") |
| **findActualString** | `utils.ts:73-93` | Find string with quote normalization |
| **preserveQuoteStyle** | `utils.ts:104-136` | Keep file's typography style |
| **Desanitization** | `utils.ts:531-550` | Handle `<fnr>`→`<function_results>` etc. |
| **getPatchForEdit** | `utils.ts:234-350` | Generate diff patch |
| **Diff timeout** | `diff.ts:9` | DIFF_TIMEOUT_MS = 5000 (5s) |
| **Tab to spaces** | `file.ts:135-140` | convertLeadingTabsToSpaces for diff display |
| **Line endings** | `fileRead.ts:51-66` | Detect CRLF/LF, preserve on write |
| **Encoding detection** | `fileRead.ts:20-49` | Detect utf8/utf16le |
| **File size limit** | `FileEditTool.ts:84` | MAX_EDIT_FILE_SIZE = 1GiB |
| **UNC path security** | `FileEditTool.ts:176-181` | Skip fs ops for `\\` paths (Windows NTLM leak) |
| **Timestamp check** | `FileEditTool.ts:289-310` | Detect concurrent modification |
| **Notebook rejection** | `FileEditTool.ts:266-273` | Reject `.ipynb` edits |
| **Similar file suggestion** | `FileEditTool.ts:230-238` | Suggest similar filename on ENOENT |
| **Empty string validation** | `FileEditTool.ts:224-264` | Handle new file vs edit case |

### Features to Strip

| Feature | Reason |
|---------|--------|
| Permission checks | No permission system |
| LSP notifications | No LSP integration |
| VSCode SDK | No VSCode integration |
| Telemetry (`logEvent`) | No data collection |
| TeamMemory secrets | No team memory system |
| Skills discovery | No skills system |
| FileHistory | No file history system |
| `readFileState` tracking | **Keep simplified version** - see below |

### Simplified readFileState

Claude Code requires reading file before edit. Keep simplified version:

```typescript
// In ToolExecutor context
class ReadFileState {
  private state = new Map<string, { timestamp: number; content: string }>()
  
  set(path: string, content: string) {
    this.state.set(path, { timestamp: Date.now(), content })
  }
  
  get(path: string) {
    return this.state.get(path)
  }
  
  has(path: string) {
    return this.state.has(path)
  }
}
```

Validation: Check `readFileState.has(file_path)` before allowing edit.

### File Writing (from Claude Code)

Claude Code's `writeTextContent` handles line ending conversion:

```typescript
// From utils/file.ts:82-96
export function writeTextContent(
  filePath: string,
  content: string,
  encoding: BufferEncoding,
  endings: LineEndingType,  // Preserve original line endings
): void {
  let toWrite = content
  if (endings === 'CRLF') {
    toWrite = content.replaceAll('\r\n', '\n').split('\n').join('\r\n')
  }
  // Claude Code uses deprecated sync write (NOT atomic)
  writeFileSyncAndFlush_DEPRECATED(filePath, toWrite, { encoding })
}
```

**Note**: Claude Code uses `writeFileSyncAndFlush_DEPRECATED` which is NOT atomic. AgentLoop may improve this with atomic write (temp file + rename) for safety, but this deviates from exact Claude Code behavior.

### Error Codes (from FileEditTool.ts)

| errorCode | Message |
|-----------|---------|
| 0 | Team memory secrets error |
| 1 | old_string == new_string |
| 2 | File in denied directory |
| 3 | File exists with empty old_string |
| 4 | File does not exist |
| 5 | .ipynb file, use NotebookEditTool |
| 6 | File not read before edit |
| 7 | File modified since read |
| 8 | String not found |
| 9 | Multiple matches without replace_all |
| 10 | File too large (>1GiB) |

---

## GlobTool

### Files to Copy from Claude Code

| Source File | Target | Copy Strategy |
|-------------|--------|---------------|
| `tools/GlobTool/GlobTool.ts` | `glob/index.ts` | Copy, strip imports |
| `utils/glob.ts` | `utils/glob.ts` | **Direct copy** - uses ripgrep |
| `utils/ripgrep.ts` | `utils/ripgrep.ts` | Copy (shared with GrepTool) |

### Implementation: Ripgrep `--files` (NOT npm glob)

Claude Code uses `rg --files` for glob matching:

```typescript
// From utils/glob.ts:66-130
export async function glob(
  filePattern: string,
  cwd: string,
  { limit, offset }: { limit: number; offset: number },
  abortSignal: AbortSignal,
): Promise<{ files: string[]; truncated: boolean }> {
  const args = [
    '--files',
    '--glob',
    searchPattern,
    '--sort=modified',
    '--no-ignore',   // Default true
    '--hidden',      // Default true
  ]
  
  const allPaths = await ripGrep(args, searchDir, abortSignal)
  
  const truncated = allPaths.length > offset + limit
  const files = allPaths.slice(offset, offset + limit)
  
  return { files, truncated }
}
```

### Input Schema

```typescript
{
  pattern: { type: 'string', description: 'The glob pattern to match files against' },
  path: { type: 'string', description: 'The directory to search in. Defaults to cwd.' }
}
```

### Output Schema

```typescript
{
  filenames: { type: 'array', items: { type: 'string' } },
  numFiles: { type: 'number' },
  durationMs: { type: 'number' },
  truncated: { type: 'boolean' }
}
```

### Environment Variables (Keep)

| Variable | Default | Purpose |
|----------|---------|---------|
| `CLAUDE_CODE_GLOB_NO_IGNORE` | `true` | Don't respect .gitignore |
| `CLAUDE_CODE_GLOB_HIDDEN` | `true` | Include hidden files |
| `CLAUDE_CODE_GLOB_TIMEOUT_SECONDS` | 20 (WSL: 60) | Timeout |

### Features to Strip

- Permission context (toolPermissionContext)
- Plugin cache exclusions (getGlobExclusionsForPluginCache)

---

## GrepTool

### Files to Copy from Claude Code

| Source File | Target | Copy Strategy |
|-------------|--------|---------------|
| `tools/GrepTool/GrepTool.ts` | `grep/index.ts` | Copy, strip imports |
| `utils/ripgrep.ts` | `utils/ripgrep.ts` | Shared with GlobTool |

### Input Schema (Complete)

```typescript
{
  pattern: { type: 'string', description: 'The regex pattern to search' },
  path: { type: 'string', description: 'File or directory to search. Defaults to cwd.' },
  glob: { type: 'string', description: 'Glob pattern filter (e.g. "*.js", "*.{ts,tsx}")' },
  output_mode: { 
    type: 'string', 
    enum: ['content', 'files_with_matches', 'count'],
    default: 'files_with_matches'
  },
  '-B': { type: 'number', description: 'Lines before match' },
  '-A': { type: 'number', description: 'Lines after match' },
  '-C': { type: 'number', description: 'Context lines (alias)' },
  context: { type: 'number', description: 'Context lines' },
  '-n': { type: 'boolean', default: true, description: 'Show line numbers' },
  '-i': { type: 'boolean', description: 'Case insensitive' },
  type: { type: 'string', description: 'File type (js/py/rust/go/java etc.)' },
  head_limit: { type: 'number', default: 250, description: 'Limit output. 0=unlimited.' },
  offset: { type: 'number', default: 0, description: 'Skip first N results' },
  multiline: { type: 'boolean', description: 'Enable multiline mode (. matches \\n)' }
}
```

### VCS Directories to Exclude (Complete List)

```typescript
const VCS_DIRECTORIES_TO_EXCLUDE = [
  '.git',
  '.svn',
  '.hg',
  '.bzr',
  '.jj',
  '.sl'
]
```

### Output Modes

| Mode | Ripgrep Flags | Output Format |
|------|---------------|---------------|
| `content` | `-n` (line numbers) | `path:line_num:content` |
| `files_with_matches` | `-l` | List of file paths |
| `count` | `-c` | `path:match_count` |

**Note**: `-n` (line numbers) only applies when `output_mode: "content"`

### Default head_limit

- 250 (prevents context bloat)
- Pass `head_limit: 0` for unlimited

### Max Columns

- `--max-columns 500` - Prevent base64/minified content from cluttering output

### Features to Strip

- Permission context (toolPermissionContext)
- Plugin cache exclusions (getGlobExclusionsForPluginCache)

---

## Ripgrep Wrapper

### Files to Copy

`utils/ripgrep.ts` - **Direct copy with stripped imports**

### Key Features to Keep

| Feature | Location | Purpose |
|---------|----------|---------|
| `ripGrep()` | 345-462 | Main search function |
| `ripGrepStream()` | 295-342 | Stream results (optional) |
| `RipgrepTimeoutError` | 98-106 | Timeout with partial results |
| `EAGAIN retry` | 391-408 | Retry with `-j 1` single-thread |
| `MAX_BUFFER_SIZE` | 80 | 20MB buffer limit |
| AbortSignal integration | Throughout | Cancel long searches |
| Platform-specific timeout | 129-133 | WSL: 60s, else: 20s |
| Windows kill signal | 174-182 | SIGTERM→SIGKILL escalation |
| Ripgrep availability test | 551-617 | First-use validation |
| `codesignRipgrepIfNecessary` | 619-678 | macOS codesign (keep) |

### Ripgrep Modes

| Mode | When | Command |
|------|------|---------|
| `system` | `rg` in PATH | `rg` |
| `builtin` | Vendored binary | `vendor/ripgrep/{arch}-{platform}/rg` |
| `embedded` | Bun bundled | Bun with argv0='rg' |

**AgentLoop**: Use `system` mode only (user installs ripgrep).

### Error Handling

| Error Code | Handling |
|------------|----------|
| 0 | Matches found |
| 1 | No matches (success) |
| 2 | Usage error |
| ENOENT/EACCES/EPERM | Reject (critical) |
| EAGAIN | Retry with `-j 1` |
| Timeout | Return partial or throw RipgrepTimeoutError |

---

## Common Utilities

### Files to Create/Copy

| Source | Target | Content |
|--------|--------|---------|
| `utils/path.ts` | `utils/path.ts` | Copy: `expandPath`, `toRelativePath` |
| `utils/file.ts` (partial) | `utils/file.ts` | Copy: `getFileModificationTime`, `findSimilarFile`, `suggestPathUnderCwd`, `writeTextContent`, `convertLeadingTabsToSpaces`, `addLineNumbers`, `formatFileSize` |
| `utils/errors.ts` | `utils/errors.ts` | Copy: `isENOENT`, `errorMessage` |
| `utils/platform.ts` | `utils/platform.ts` | Copy: `getPlatform` (detect WSL) |
| `utils/fsOperations.ts` | `utils/fsOperations.ts` | Copy: `getFsImplementation` |

### path.ts

```typescript
// Copy from claude-code/src/utils/path.ts
export function expandPath(path: string): string { ... }
export function toRelativePath(absolutePath: string): string { ... }
```

### file.ts (Selected Functions)

```typescript
// Copy these functions from claude-code/src/utils/file.ts
export function getFileModificationTime(path: string): number { ... }
export function findSimilarFile(path: string): string | null { ... }
export async function suggestPathUnderCwd(path: string): Promise<string | null> { ... }
export function writeTextContent(...): void { ... }
export function convertLeadingTabsToSpaces(content: string): string { ... }
export function addLineNumbers({ content, startLine }: { content: string; startLine: number }): string { ... }
export function formatFileSize(bytes: number): string { ... }
```

---

## File Structure

```
agentloop/src/
├── utils/
│   ├── path.ts             # expandPath, toRelativePath
│   ├── file.ts             # getFileModificationTime, writeTextContent, etc.
│   ├── fileRead.ts         # readFileSyncWithMetadata, detectLineEndings
│   ├── diff.ts             # getPatchForDisplay, getPatchFromContents
│   ├── ripgrep.ts          # ripGrep, RipgrepTimeoutError
│   ├── glob.ts             # glob (uses ripgrep)
│   ├── errors.ts           # isENOENT, errorMessage
│   ├── platform.ts         # getPlatform
│   └── fsOperations.ts     # getFsImplementation
├── tools/
│   ├── file-edit/
│   │   ├── index.ts        # Tool definition
│   │   ├── utils.ts        # String matching, patch logic
│   │   ├── types.ts        # Input/output types
│   │   └── prompt.ts       # Tool description
│   ├── glob/
│   │   └── index.ts        # Tool definition (uses utils/glob.ts)
│   ├── grep/
│   │   ├── index.ts        # Tool definition
│   │   └── prompt.ts       # Tool description
│   ├── file-read.ts        # Existing
│   ├── file-write.ts       # Existing
│   ├── bash.ts             # Existing
│   ├── registry.ts         # Existing
│   ├── executor.ts         # Existing (add ReadFileState)
│   └── index.ts            # Register all tools
```

---

## Dependencies

### npm Packages

| Package | Purpose | Version |
|---------|---------|---------|
| `diff` | Patch generation | latest |
| `lodash-es` | memoize (ripgrep.ts) | latest |
| `glob` npm package | **NOT USED** - use ripgrep instead | - |

### System Dependencies

| Dependency | Required | Installation |
|------------|----------|--------------|
| ripgrep (`rg`) | Yes | `brew install ripgrep` / `apt install ripgrep` |

---

## Features Summary

### FileEditTool

| Feature | Keep | Strip |
|---------|------|-------|
| Quote normalization | ✅ | - |
| Desanitization | ✅ | - |
| Line endings (CRLF/LF) | ✅ | - |
| Encoding detection | ✅ | - |
| File size limit (1GiB) | ✅ | - |
| UNC path security | ✅ | - |
| Timestamp check | ✅ | - |
| Notebook rejection | ✅ | - |
| Similar file suggestion | ✅ | - |
| Empty string validation | ✅ | - |
| writeFile + line endings | ✅ | - |
| readFileState check | ✅ (simplified) | - |
| Permission checks | - | ✅ |
| LSP notifications | - | ✅ |
| VSCode SDK | - | ✅ |
| Telemetry | - | ✅ |
| TeamMemory | - | ✅ |
| Skills | - | ✅ |
| FileHistory | - | ✅ |

### GlobTool

| Feature | Keep | Strip |
|---------|------|-------|
| Ripgrep `--files` | ✅ | - |
| Sort by mtime | ✅ | - |
| Hidden files | ✅ | - |
| No-ignore option | ✅ | - |
| Result limit | ✅ | - |
| AbortSignal | ✅ | - |
| Permissions | - | ✅ |
| Plugin cache | - | ✅ |

### GrepTool

| Feature | Keep | Strip |
|---------|------|-------|
| All output modes | ✅ | - |
| Context lines (-A/-B/-C) | ✅ | - |
| Case insensitive | ✅ | - |
| File type filter | ✅ | - |
| Glob filter | ✅ | - |
| Multiline mode | ✅ | - |
| Pagination (head_limit/offset) | ✅ | - |
| VCS exclusions (6 dirs) | ✅ | - |
| Max columns (500) | ✅ | - |
| AbortSignal | ✅ | - |
| EAGAIN retry | ✅ | - |
| Timeout handling | ✅ | - |
| Permissions | - | ✅ |
| Plugin cache | - | ✅ |

---

## Implementation Order

1. **Install dependencies**: `bun add diff lodash-es`
2. **Copy utility files**:
   - `utils/path.ts`
   - `utils/file.ts` (partial)
   - `utils/fileRead.ts`
   - `utils/diff.ts`
   - `utils/ripgrep.ts`
   - `utils/glob.ts`
   - `utils/errors.ts`
   - `utils/platform.ts`
   - `utils/fsOperations.ts`
3. **Copy FileEditTool**:
   - `tools/file-edit/types.ts`
   - `tools/file-edit/utils.ts`
   - `tools/file-edit/prompt.ts`
   - `tools/file-edit/index.ts`
4. **Copy GlobTool**:
   - `tools/glob/index.ts`
5. **Copy GrepTool**:
   - `tools/grep/prompt.ts`
   - `tools/grep/index.ts`
6. **Update executor.ts**: Add ReadFileState
7. **Update tools/index.ts**: Register new tools
8. **Strip imports**: Remove cloud-service imports from copied files
9. **Type adaptation**: Adapt Zod schemas to JSONSchema7
10. **Test**: Verify all tools work

---

## Success Criteria

- Tool names match Claude Code: `Edit`, `Glob`, `Grep`
- FileEditTool handles all validation cases (10 error codes)
- FileEditTool preserves line endings and encoding
- FileEditTool rejects concurrent modifications
- GlobTool uses ripgrep `--files` (not npm glob)
- GrepTool supports all 3 output modes + all parameters
- GrepTool handles timeout with partial results
- Ripgrep wrapper supports AbortSignal, EAGAIN retry
- All tools work without cloud dependencies
- Tests pass