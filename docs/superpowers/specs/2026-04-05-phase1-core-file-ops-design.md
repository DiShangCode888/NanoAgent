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
| **Timestamp check** | `FileEditTool.ts:289-310` | Detect concurrent modification (Windows fallback: compare content if mtime changed) |
| **Notebook rejection** | `FileEditTool.ts:266-273` | Reject `.ipynb` edits |
| **Similar file suggestion** | `FileEditTool.ts:230-238` | Suggest similar filename on ENOENT |
| **Empty string validation** | `FileEditTool.ts:224-264` | Handle new file vs edit case |

### Desanitization (Multi-Provider Compatibility)

**Problem**: Anthropic API sanitizes specific XML-like tags, model outputs sanitized versions. FileEditTool must desanitize to match original strings in files.

**Sanitized Tags**:
```typescript
const DESANITIZATIONS: Record<string, string> = {
  '<fnr>': '<function_results>',
  '<n>': '<name>',
  '</n>': '</name>',
  '<o>': '<output>',
  '</o>': '</output>',
  '<e>': '<error>',
  '\n\nH:': '\n\nHuman:',
  '\n\nA:': '\n\nAssistant:',
  // ... more mappings in utils.ts:531-550
}
```

**Solution**: Always attempt desanitization (no side effects for non-Anthropic providers):
- Exact match first
- If not found, try desanitized match
- Sanitized strings rarely appear in normal code, so no false positives for OpenAI/DeepSeek/etc.

```typescript
export function findActualString(fileContent: string, searchString: string): string | null {
  // Exact match first
  if (fileContent.includes(searchString)) return searchString
  
  // Try desanitization (for Anthropic API compatibility)
  const { result: desanitized } = desanitizeMatchString(searchString)
  if (fileContent.includes(desanitized)) return desanitized
  
  return null
}
```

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
  private state = new Map<string, { 
    timestamp: number
    content: string
    offset?: number      // For partial reads
    limit?: number       // For partial reads
  }>()
  
  set(path: string, content: string, offset?: number, limit?: number) {
    this.state.set(path, { 
      timestamp: Date.now(), 
      content,
      offset,
      limit
    })
  }
  
  get(path: string) {
    return this.state.get(path)
  }
  
  has(path: string) {
    return this.state.has(path)
  }
}
```

**Validation**: Check `readFileState.has(file_path)` and `!isPartialView` before allowing edit.

**Partial read**: If file was read with offset/limit, it's a partial view and cannot be edited. Must read full file first.

### Timestamp Check (Windows Fallback)

On Windows, file modification timestamps can change without content changes (cloud sync, antivirus). For full file reads, compare content as fallback to avoid false positives.

```typescript
if (lastWriteTime > readTimestamp.timestamp) {
  const isFullRead = !readTimestamp.offset && !readTimestamp.limit
  if (isFullRead && fileContent === readTimestamp.content) {
    // Content unchanged, safe to proceed (Windows cloud sync/antivirus false positive)
  } else {
    return { result: false, message: 'File has been modified since read...' }
  }
}
```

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

| errorCode | Message | AgentLoop Notes |
|-----------|---------|-----------------|
| 0 | Team memory secrets error | **Never triggered** (TeamMemory stripped) |
| 1 | old_string == new_string | - |
| 2 | File in denied directory | **Never triggered** (Permissions stripped) |
| 3 | File exists with empty old_string | - |
| 4 | File does not exist | - |
| 5 | .ipynb file | **Modify message**: "Notebook files (.ipynb) are not supported" (NotebookEditTool not implemented) |
| 6 | File not read before edit | - |
| 7 | File modified since read | - |
| 8 | String not found | - |
| 9 | Multiple matches without replace_all | - |
| 10 | File too large (>1GiB) | - |

**AgentLoop Simplification**:
- Error codes 0, 2 will never trigger (TeamMemory, Permissions stripped)
- Error code 5 message should be modified since NotebookEditTool is not implemented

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

### Result Sorting

- **Production**: Sort by modification time (most recent first)
- **Test environment** (`NODE_ENV=test`): Sort alphabetically for determinism
- **Tie-breaker**: Alphabetical order for files with same mtime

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
  glob: { 
    type: 'string', 
    description: 'Glob pattern filter (e.g. "*.js", "*.{ts,tsx}"). Supports space/comma separation.'
  },
  output_mode: { 
    type: 'string', 
    enum: ['content', 'files_with_matches', 'count'],
    default: 'files_with_matches'
  },
  '-B': { type: 'number', description: 'Lines before match' },
  '-A': { type: 'number', description: 'Lines after match' },
  '-C': { type: 'number', description: 'Context lines (alias)' },
  context: { type: 'number', description: 'Context lines' },
  '-n': { 
    type: 'boolean', 
    default: true, 
    description: 'Show line numbers (content mode only, ignored in other modes)' 
  },
  '-i': { type: 'boolean', description: 'Case insensitive' },
  type: { type: 'string', description: 'File type (js/py/rust/go/java etc.)' },
  head_limit: { 
    type: 'number', 
    default: 250, 
    description: 'Limit output. Default 250. Pass 0 for unlimited.' 
  },
  offset: { type: 'number', default: 0, description: 'Skip first N results' },
  multiline: { type: 'boolean', description: 'Enable multiline mode (. matches \\n)' }
}
```

### glob Parameter Parsing

```typescript
// Space separated: "*.js *.ts" → ["*.js", "*.ts"]
// Comma separated: "*.js,*.ts" → ["*.js", "*.ts"]
// Brace protected: "*.{ts,tsx}" → ["*.{ts,tsx}"] (not split)
const globPatterns: string[] = []
const rawPatterns = glob.split(/\s+/)
for (const rawPattern of rawPatterns) {
  if (rawPattern.includes('{') && rawPattern.includes('}')) {
    globPatterns.push(rawPattern)  // Preserve brace patterns
  } else {
    globPatterns.push(...rawPattern.split(',').filter(Boolean))
  }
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

**AgentLoop Decision**: Use `system` mode only (user installs ripgrep).

**Code Simplification Option**:
- Can remove `builtin`/`embedded` mode logic from `ripgrep.ts`
- Remove `getRipgrepConfig()` memoization, always use `rg`
- Remove `codesignRipgrepIfNecessary()` (only for builtin mode)
- Remove `isInBundledMode()` check

**Or Keep Full Code**: Preserve all modes for future vendor binary option. Recommendation: simplify for now, add vendor binary later if needed.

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

| Package | Version | Purpose |
|---------|---------|---------|
| `diff` | ^5.2.0 | Patch generation (`structuredPatch`, `createPatch`) |
| `lodash-es` | ^4.17.21 | `memoize` (ripgrep.ts), `uniqBy` (tool dedup) |
| `glob` npm package | - | **NOT USED** - use ripgrep instead |

**Note**: Specify exact versions to avoid future breaking changes.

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