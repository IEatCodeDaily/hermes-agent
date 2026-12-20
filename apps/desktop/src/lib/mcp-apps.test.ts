import { describe, expect, it } from 'vitest'

import { upsertToolPart } from '@/lib/chat-messages/tool-parts'
import type { ChatMessagePart } from '@/lib/chat-messages/types'

import { MCP_UI_META_KEY, mcpAppCsp, mcpAppDocument, mcpAppFromEventMeta, mcpAppToolResult } from './mcp-apps'

const APP_META = {
  [MCP_UI_META_KEY]: { resourceUri: 'ui://maple/investigate-v1.html' },
  serverId: 'maple-app'
}

describe('mcpAppFromEventMeta', () => {
  it('reads the ui:// page and its server from a tool event', () => {
    expect(mcpAppFromEventMeta(APP_META)).toEqual({ resourceUri: 'ui://maple/investigate-v1.html', serverId: 'maple-app' })
  })

  it('declines a reference that cannot be read (no server, another scheme, malformed)', () => {
    expect(mcpAppFromEventMeta({ [MCP_UI_META_KEY]: { resourceUri: 'ui://x' } })).toBeUndefined()
    expect(mcpAppFromEventMeta({ ...APP_META, [MCP_UI_META_KEY]: { resourceUri: 'https://x' } })).toBeUndefined()
    expect(mcpAppFromEventMeta({ [MCP_UI_META_KEY]: 'ui://maple/investigate-v1.html', serverId: 'maple-app' })).toBeUndefined()
    expect(mcpAppFromEventMeta(undefined)).toBeUndefined()
  })
})

describe('mcpAppToolResult', () => {
  it('is the CallToolResult the view receives: text under content, structuredContent kept, isError from either side', () => {
    expect(mcpAppToolResult({ result: '{}', structuredContent: { traces: [1] } })).toEqual({
      content: [{ type: 'text', text: '{}' }],
      isError: false,
      structuredContent: { traces: [1] }
    })
    expect(mcpAppToolResult({ result: 'Executor needs approval', error: 'Executor needs approval' }, true)).toEqual({
      content: [{ type: 'text', text: 'Executor needs approval' }],
      isError: true
    })
    expect(mcpAppToolResult({ traces: [] })).toEqual({ content: [{ type: 'text', text: '{"traces":[]}' }], isError: false })
    expect(mcpAppToolResult('plain', true)).toEqual({ content: [{ type: 'text', text: 'plain' }], isError: true })
    // The canonical gateway delivers the handler JSON as text; the view still gets the structured result.
    expect(mcpAppToolResult(JSON.stringify({ result: '{}', structuredContent: { traces: [] } }))).toEqual({
      content: [{ type: 'text', text: '{}' }],
      isError: false,
      structuredContent: { traces: [] }
    })
  })
})

describe('mcpAppCsp', () => {
  it('is the spec default when the resource declares nothing', () => {
    expect(mcpAppCsp(undefined)).toBe(
      "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'none'; " +
        "img-src 'self' data:; font-src 'self'; media-src 'self' data:; frame-src 'none'; base-uri 'self'; object-src 'none'; form-action 'none'"
    )
  })

  it('widens only by validated declared domains and drops anything that could inject a directive', () => {
    const csp = mcpAppCsp({
      csp: {
        connectDomains: ['https://api.maple.test', 'wss://live.maple.test', "https://x.test'; script-src *", 'https://u:p@h.test'],
        resourceDomains: ['https://*.cdn.test', 'ftp://cdn.test', 'not a url'],
        frameDomains: ['https://player.test'],
        baseUriDomains: ['https://base.test/path']
      }
    })
    expect(csp).toContain("connect-src 'self' https://api.maple.test wss://live.maple.test")
    expect(csp).toContain("script-src 'self' 'unsafe-inline' https://*.cdn.test")
    expect(csp).toContain('frame-src https://player.test')
    expect(csp).toContain("base-uri 'self'")
    expect(csp).not.toContain('script-src *')
    expect(csp).not.toContain('u:p@')
    expect(csp).not.toContain('base.test')
    expect(csp).not.toContain('ftp:')
  })
})

describe('mcpAppDocument', () => {
  it('inserts the policy after the doctype, before any script', () => {
    const html = mcpAppDocument([{ uri: 'ui://a', mimeType: 'text/html;profile=mcp-app', text: '<!doctype html>\n<html><head><script>x()</script></head></html>' }])
    expect(html.startsWith('<!doctype html><meta http-equiv="Content-Security-Policy"')).toBe(true)
    expect(html.endsWith('\n<html><head><script>x()</script></head></html>')).toBe(true)
  })

  it('lands before the document when there is no doctype, and decodes a blob page', () => {
    const blob = Buffer.from('<html></html>').toString('base64')
    expect(mcpAppDocument([{ uri: 'ui://a', blob, _meta: { ui: { csp: { connectDomains: ['https://api.test'] } } } }])).toBe(
      `<meta http-equiv="Content-Security-Policy" content="${mcpAppCsp({ csp: { connectDomains: ['https://api.test'] } })}"><html></html>`
    )
  })

  it('refuses a resource that is not a text page', () => {
    expect(() => mcpAppDocument([{ uri: 'ui://a', mimeType: 'image/png', blob: '!!!' }])).toThrow('not a text page')
    expect(() => mcpAppDocument(undefined)).toThrow('not a text page')
  })
})

describe('upsertToolPart with an MCP App reference', () => {
  it("carries the app on the row from tool.start and keeps it through a completion that doesn't repeat it", () => {
    let parts: ChatMessagePart[] = []
    parts = upsertToolPart(parts, { tool_id: 'call-1', name: 'mcp__maple_app__search_traces', args: { limit: 25 }, _meta: APP_META }, 'running')
    expect(parts[0]).toMatchObject({ type: 'tool-call', mcp: { app: { resourceUri: 'ui://maple/investigate-v1.html', serverId: 'maple-app' } } })
    parts = upsertToolPart(parts, { tool_id: 'call-1', name: 'mcp__maple_app__search_traces', args: { limit: 25 }, result: { result: '{}' } }, 'complete')
    expect(parts[0]).toMatchObject({ mcp: { app: { resourceUri: 'ui://maple/investigate-v1.html' } }, result: { result: '{}' } })
  })

  it('leaves a tool without a reference unchanged', () => {
    const parts = upsertToolPart([], { tool_id: 'call-2', name: 'read_file', args: { path: 'a' } }, 'running')
    expect(parts[0]).not.toHaveProperty('mcp')
    expect(upsertToolPart([], { tool_id: 'call-3', name: 'mcp__x__y', args: {}, _meta: { [MCP_UI_META_KEY]: { resourceUri: 'https://x' }, serverId: 'x' } }, 'running')[0]).not.toHaveProperty('mcp')
  })
})
