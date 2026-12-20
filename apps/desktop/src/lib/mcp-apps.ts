import type { McpAppMetadata } from '@assistant-ui/react'

/** The `_meta` key an MCP tool carries when it links an app (ext-apps, SEP-1865: `_meta.ui.resourceUri`). */
export const MCP_UI_META_KEY = 'ui'
/** Upper bound for the height a view asks for through `ui/notifications/size-changed`. */
export const MCP_APP_MAX_HEIGHT = 800

type UnknownRecord = Record<string, unknown>

function record(value: unknown): UnknownRecord | undefined {
  return value && typeof value === 'object' && !Array.isArray(value) ? (value as UnknownRecord) : undefined
}

/** A result row from either gateway: the TUI gateway parses the tool's JSON, the canonical one sends the text. */
function parseRecord(value: unknown): UnknownRecord | undefined {
  if (typeof value === 'string') {
    try {
      return record(JSON.parse(value))
    } catch {
      return undefined
    }
  }
  return record(value)
}

/**
 * `mcp.app` for a tool event's `_meta` (the gateway's `tools.mcp.schema.mcp_app_meta`): the `ui://`
 * page a host renders and the configured server it reads the page from. Undefined unless both are
 * well-formed, so a malformed reference falls back to the generic tool row instead of a blank view.
 */
export function mcpAppFromEventMeta(meta: unknown): McpAppMetadata | undefined {
  const row = record(meta)
  const resourceUri = record(row?.[MCP_UI_META_KEY])?.resourceUri
  const serverId = row?.serverId
  if (typeof resourceUri !== 'string' || !resourceUri.startsWith('ui://') || typeof serverId !== 'string' || !serverId) {
    return undefined
  }
  return { resourceUri, serverId }
}

/**
 * The `mcp` field a tool event adds to its row — `{ mcp: { app } }` when the event's `_meta` links
 * an MCP App, `{}` otherwise — shaped to spread into a part without a branch at the call site.
 */
export function mcpAppEventField(meta: unknown): { mcp?: McpAppMetadata } {
  const app = mcpAppFromEventMeta(meta)
  return app ? { mcp: { app } } : {}
}

/**
 * The result a view receives as `ui/notifications/tool-result`, the MCP `CallToolResult`. The
 * gateway's parsed tool result is the model-facing handler JSON (`{result: text, structuredContent?}`),
 * so the text goes back under `content`, the way `acp_adapter.tools.build_tool_complete` restores it.
 */
export function mcpAppToolResult(result: unknown, isError = false): Record<string, unknown> {
  const row = parseRecord(result)
  if (!row || !('result' in row)) {
    const text = typeof result === 'string' ? result : (JSON.stringify(result) ?? '')
    return { content: [{ type: 'text', text }], isError }
  }
  const text = row.result
  return {
    content: [{ type: 'text', text: typeof text === 'string' ? text : JSON.stringify(text) }],
    isError: isError || typeof row.error === 'string',
    ...(row.structuredContent !== undefined ? { structuredContent: row.structuredContent } : {})
  }
}

/** An origin a CSP directive may carry: `https?://host[:port]` (`wss?://` for connections), an
 *  optional `*.` subdomain wildcard, nothing else — no path, query, credentials or separators, so a
 *  declared domain can never inject a directive. Ported from assistant-ui's MCP Apps host. */
function allowedOrigin(value: unknown, sockets: boolean): value is string {
  if (
    typeof value !== 'string' ||
    !(sockets ? /^(?:https?|wss?):\/\//i : /^https?:\/\//i).test(value) ||
    /[\s;'"`,]/.test(value)
  ) {
    return false
  }
  try {
    const url = new URL(value.replace('://*.', '://wildcard.'))
    return url.username === '' && url.password === '' && url.pathname === '/' && url.search === '' && url.hash === ''
  } catch {
    return false
  }
}

function domains(values: unknown, sockets = false): string[] {
  return Array.isArray(values) ? [...new Set(values.filter((value): value is string => allowedOrigin(value, sockets)))] : []
}

/**
 * The spec's policy for a view, widened only by the domains its resource declares under `_meta.ui.csp`
 * (SEP-1865: the host MUST enforce it). Delivered as a `<meta>`, the one lever that reaches both a
 * srcdoc frame (inherits the renderer's policy) and the browser-hosted preview shell.
 */
export function mcpAppCsp(ui: unknown): string {
  const csp = record(record(ui)?.csp)
  const resource = domains(csp?.resourceDomains)
  const frame = domains(csp?.frameDomains)
  const base = domains(csp?.baseUriDomains)
  const connect = domains(csp?.connectDomains, true)
  const directive = (name: string, ...values: string[]) => `${name} ${values.join(' ')}`
  return [
    "default-src 'none'",
    directive('script-src', "'self'", "'unsafe-inline'", ...resource),
    directive('style-src', "'self'", "'unsafe-inline'", ...resource),
    directive('connect-src', ...(connect.length ? ["'self'", ...connect] : ["'none'"])),
    directive('img-src', "'self'", 'data:', ...resource),
    directive('font-src', "'self'", ...resource),
    directive('media-src', "'self'", 'data:', ...resource),
    directive('frame-src', ...(frame.length ? frame : ["'none'"])),
    directive('base-uri', ...(base.length ? base : ["'self'"])),
    "object-src 'none'",
    "form-action 'none'"
  ].join('; ')
}

/** Index right after a leading doctype, past any comments before it: a `<meta>` there lands in
 *  `<head>` ahead of any script, whatever follows. 0 when there is none. */
function afterDoctype(html: string): number {
  let offset = 0
  while (offset < html.length) {
    const whitespace = html.slice(offset).match(/^[\t\n\f\r ]+/)?.[0]
    if (whitespace) {
      offset += whitespace.length
      continue
    }
    if (html.startsWith('<!--', offset)) {
      if (html.startsWith('<!-->', offset)) {
        offset += 5
        continue
      }
      if (html.startsWith('<!--->', offset)) {
        offset += 6
        continue
      }
      const end = html.indexOf('-->', offset + 4)
      const bangEnd = html.indexOf('--!>', offset + 4)
      if (end === -1 && bangEnd === -1) {
        return 0
      }
      offset = bangEnd !== -1 && (end === -1 || bangEnd < end) ? bangEnd + 4 : end + 3
      continue
    }
    if (html.slice(offset, offset + 9).toLowerCase() === '<!doctype') {
      break
    }
    if (html.startsWith('<?', offset) || html.startsWith('<!', offset)) {
      const bogusEnd = html.indexOf('>', offset + 2)
      if (bogusEnd === -1) {
        return 0
      }
      offset = bogusEnd + 1
      continue
    }
    break
  }
  if (html.slice(offset, offset + 9).toLowerCase() !== '<!doctype') {
    return offset
  }
  const end = html.indexOf('>', offset + 9)
  return end === -1 ? 0 : end + 1
}

function contentText(block: UnknownRecord): string | undefined {
  if (typeof block.text === 'string') {
    return block.text
  }
  if (typeof block.blob === 'string') {
    try {
      return new TextDecoder().decode(Uint8Array.from(atob(block.blob), char => char.charCodeAt(0)))
    } catch {
      return undefined
    }
  }
  return undefined
}

/**
 * The page a view runs in: the server's HTML (`resources/read` contents, text or base64 blob) with
 * the spec's CSP `<meta>` inserted. Throws when the resource is not an HTML page.
 */
export function mcpAppDocument(contents: unknown): string {
  const blocks = Array.isArray(contents) ? contents : []
  const block = blocks.map(record).find(row => row && contentText(row) !== undefined)
  const html = block ? contentText(block) : undefined
  if (!block || html === undefined) {
    throw new Error('The MCP App resource is not a text page')
  }
  const policy = mcpAppCsp(record(record(block._meta)?.ui))
  const at = afterDoctype(html)
  return `${html.slice(0, at)}<meta http-equiv="Content-Security-Policy" content="${policy}">${html.slice(at)}`
}
