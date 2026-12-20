import type { McpAppMetadata, ToolCallMessagePartProps } from '@assistant-ui/react'
import { useStore } from '@nanostores/react'
import { useEffect, useRef, useState } from 'react'

import { useSessionView } from '@/app/chat/session-view'
import { useIsDark } from '@/components/assistant-ui/embeds/use-is-dark'
import { PreviewDocumentFrame } from '@/components/ui/preview-document-frame'
import { MCP_APP_MAX_HEIGHT, mcpAppDocument, mcpAppToolResult } from '@/lib/mcp-apps'
import { $gateway } from '@/store/gateway'
import { requestForOwnedSession } from '@/store/session-states'

/** Reading the page: a cold lazy server spawns first, so allow for that, not just the RPC. */
const LOAD_TIMEOUT_MS = 45_000
/** The view's own `ui/notifications/size-changed` moves it from here to at most MCP_APP_MAX_HEIGHT. */
const INITIAL_HEIGHT = 120
/** The version is advisory and the hello's identity resolver costs seconds on a cold start. */
const HOST_INFO = { name: 'hermes-desktop', version: '0' }

interface JsonRpcMessage {
  jsonrpc: '2.0'
  id?: number | string
  method?: string
  params?: unknown
}

type McpAppToolProps = ToolCallMessagePartProps & { app: McpAppMetadata }

/**
 * An MCP App (SEP-1865): the `ui://` view the tool's server links, shown the call's own result. The
 * page comes from the agent's `resources/read` (`mcp.servers.read_resource`, the server the event's
 * `_meta` names) and runs in the app's guest posture — `sandbox="allow-scripts"`, opaque origin, no
 * `allow-same-origin`, under the spec's CSP — so it reaches nothing of the app and holds only its
 * own result. The bridge answers `ui/initialize`, then delivers `tool-input` / `tool-result` once
 * the view reports `initialized`, and follows `size-changed`. Nothing is proxied back to the MCP
 * server (no `serverTools` / `serverResources` / `updateModelContext` / `message`): those would need
 * the approval path a tool call takes, so they are not declared and a view runs in its
 * local-interaction mode.
 */
export function McpAppTool({ app, args, argsText, result, isError }: McpAppToolProps) {
  const sessionId = useStore(useSessionView().$runtimeId)
  const dark = useIsDark()
  const container = useRef<HTMLDivElement | null>(null)
  const [page, setPage] = useState<{ html: string; key: string } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [height, setHeight] = useState(INITIAL_HEIGHT)
  const { resourceUri, serverId } = app

  useEffect(() => {
    let cancelled = false
    setPage(null)
    setError(null)
    if (!serverId) {
      setError('This MCP App did not name its server.')
      return
    }
    const gateway = $gateway.get()
    if (!gateway) {
      setError('The gateway is not connected.')
      return
    }
    requestForOwnedSession<{ contents?: unknown }>(
      sessionId,
      gateway.request.bind(gateway) as typeof gateway.request,
      'mcp.servers.read_resource',
      { name: serverId, uri: resourceUri },
      LOAD_TIMEOUT_MS
    )
      .then(reply => {
        if (!cancelled) {
          setPage({ html: mcpAppDocument(reply.contents), key: `${serverId} ${resourceUri}` })
        }
      })
      .catch((cause: unknown) => {
        if (!cancelled) {
          setError(cause instanceof Error ? cause.message : String(cause))
        }
      })
    return () => {
      cancelled = true
    }
  }, [resourceUri, serverId, sessionId])

  // The running call's args and result, as the view receives them. A running call with no parsed
  // args yet sends nothing: `ui/notifications/tool-input` is "the complete arguments", once.
  const input = result === undefined && (argsText === '' || argsText === '{}') ? undefined : args
  const output = result !== undefined ? mcpAppToolResult(result, isError) : undefined
  const latest = useRef({ input, output, dark, initialized: false, sentInput: undefined as unknown, sentOutput: undefined as unknown })
  latest.current.input = input
  latest.current.output = output
  latest.current.dark = dark
  // Set by the bridge effect below; the effects that follow a new input/result/theme call in.
  const bridge = useRef<{ send: (message: JsonRpcMessage) => void; deliver: () => void }>({
    send: () => undefined,
    deliver: () => undefined
  })

  useEffect(() => {
    if (!page) {
      return
    }
    const state = latest.current
    state.initialized = false
    state.sentInput = undefined
    state.sentOutput = undefined
    const viewWindow = (): Window | null => container.current?.querySelector('iframe')?.contentWindow ?? null
    const send = (message: JsonRpcMessage): void => viewWindow()?.postMessage(message, '*')
    const deliver = (): void => {
      if (!state.initialized) {
        return
      }
      if (state.input !== undefined && state.input !== state.sentInput) {
        send({ jsonrpc: '2.0', method: 'ui/notifications/tool-input', params: { arguments: state.input } })
        state.sentInput = state.input
      }
      if (state.output !== undefined && state.output !== state.sentOutput) {
        send({ jsonrpc: '2.0', method: 'ui/notifications/tool-result', params: state.output })
        state.sentOutput = state.output
      }
    }
    bridge.current = { send, deliver }
    const onMessage = (event: MessageEvent) => {
      // Only the view itself (the preview shell relays the guest's messages as its own).
      const source = viewWindow()
      if (!source || event.source !== source) {
        return
      }
      const message = event.data as JsonRpcMessage | null
      if (!message || message.jsonrpc !== '2.0' || typeof message.method !== 'string') {
        return
      }
      if (message.id === undefined) {
        if (message.method === 'ui/notifications/initialized') {
          state.initialized = true
          deliver()
        } else if (message.method === 'ui/notifications/size-changed') {
          const params = (message.params ?? {}) as { height?: unknown }
          if (typeof params.height === 'number' && Number.isFinite(params.height)) {
            setHeight(Math.max(0, Math.min(params.height, MCP_APP_MAX_HEIGHT)))
          }
        }
        return
      }
      if (message.method === 'ui/initialize') {
        const params = (message.params ?? {}) as { protocolVersion?: unknown }
        send({
          jsonrpc: '2.0',
          id: message.id,
          result: {
            protocolVersion: typeof params.protocolVersion === 'string' ? params.protocolVersion : '2026-01-26',
            hostInfo: HOST_INFO,
            hostContext: {
              theme: latest.current.dark ? 'dark' : 'light',
              displayMode: 'inline',
              platform: 'desktop',
              locale: navigator.language,
              timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone
            },
            hostCapabilities: {}
          }
        })
        return
      }
      send({ jsonrpc: '2.0', id: message.id, error: { code: -32601, message: `Method not found: ${message.method}` } })
    }
    window.addEventListener('message', onMessage)
    return () => {
      window.removeEventListener('message', onMessage)
      bridge.current = { send: () => undefined, deliver: () => undefined }
    }
  }, [page, latest, bridge])

  useEffect(() => {
    bridge.current.deliver()
  }, [input, output, bridge])

  useEffect(() => {
    if (latest.current.initialized) {
      bridge.current.send({ jsonrpc: '2.0', method: 'ui/notifications/host-context-changed', params: { theme: dark ? 'dark' : 'light' } })
    }
  }, [dark, latest, bridge])

  return (
    <div className="mt-1.5 w-full min-w-0" data-mcp-app-resource={resourceUri} ref={container}>
      {error ? (
        <p className="text-(--ui-text-secondary) px-2 py-1 text-xs">MCP App unavailable: {error}</p>
      ) : page ? (
        <PreviewDocumentFrame
          className="block w-full rounded-md border-0 bg-transparent"
          key={page.key}
          sandbox="allow-scripts"
          srcDoc={page.html}
          style={{ height }}
          title={`MCP App ${resourceUri}`}
        />
      ) : (
        <p className="text-(--ui-text-secondary) px-2 py-1 text-xs">Loading MCP App…</p>
      )}
    </div>
  )
}
