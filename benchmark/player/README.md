# Benchmark & E2E Media Player (`benchmark/player`)

A Video.js 10 + React player for end-to-end (E2E) testing and benchmarking of **Publisher → MediaMTX / SRS → Player** pipelines over **HLS** and **WHEP (WebRTC)**.

## Quick Start

```powershell
cd D:\oplbackend\benchmark\player
npm install
npm run dev       # Starts Vite dev server at http://localhost:5173/
```

Other commands:

```powershell
npm run build     # Type-check (tsc -b) and build production bundle
npm test          # Run Vitest unit tests (src/whep.test.ts)
npm run lint      # Run oxlint
npm run test:e2e  # Run Playwright E2E tests
```

## Non-Interactive Auto-Connect (URL Query Parameters)

Agents and Playwright scripts can launch a stream directly without filling the form:

| Parameter | Values | Description |
|---|---|---|
| `protocol` | `hls` \| `whep` | Selects the streaming protocol tab (default: `hls`). |
| `url` | URL-encoded HTTP/HTTPS URL | Populates the HLS playlist or WHEP endpoint input. |
| `engine` | `auto` \| `native` \| `mse` | HLS playback engine preference (default: `auto`). |
| `iceServers` | URL-encoded JSON array | Optional `RTCIceServer[]` JSON for WHEP. |
| `autoconnect` | `1` \| `true` | Validates inputs and starts playback immediately on load. |

**Example (HLS):**
```text
http://localhost:5173/?protocol=hls&url=https%3A%2F%2Ftest-streams.mux.dev%2Fx36xhzz%2Fx36xhzz.m3u8&autoconnect=1
```

**Example (WHEP):**
```text
http://localhost:5173/?protocol=whep&url=http%3A%2F%2Flocalhost%3A1985%2Frtc%2Fv1%2Fwhep%2F%3Fapp%3Dlive%26stream%3Dtest&autoconnect=1
```

## Keyboard Shortcuts

Focus the player stage (`[data-testid="player-stage"]`, `tabIndex={0}`) to use:

| Key | Action |
|---|---|
| `Space` or `k` | Toggle Play / Pause |
| `m` | Toggle Mute / Unmute |
| `f` | Toggle Fullscreen |
| `ArrowLeft` / `ArrowRight` | Seek `-5s` / `+5s` (finite-duration streams) |
| `ArrowUp` / `ArrowDown` | Volume `+10%` / `-10%` |

*(Shortcuts are ignored when focus is inside an `<input>`, `<textarea>`, or `<select>`.)*

## E2E Automation Selectors (`data-testid`)

- `status-pill` — header connection status (`Ready to connect`, `Connecting`, `Loading stream`, `Ready`, `Live`, `Buffering`, `Connection error`)
- `protocol-tab-hls` / `protocol-tab-whep` — protocol switcher tabs
- `stream-url-input` — HLS playlist URL or WHEP endpoint URL input
- `playback-engine-select` — HLS engine selector (`auto`, `native`, `mse`)
- `ice-servers-input` — WHEP ICE servers JSON textarea
- `connect-button` / `disconnect-button` — start/stop session controls
- `player-stage` — focusable player container
- `error-banner` — error alert banner (rendered only on error)
- `diagnostics-panel` — runtime telemetry panel

## Programmatic Diagnostics (`window.__PLAYER_DIAGNOSTICS__`)

The player exposes a read-only snapshot on `window.__PLAYER_DIAGNOSTICS__` for deterministic E2E assertions:

```ts
{
  protocol: 'hls' | 'whep',
  active: boolean,
  status: 'idle' | 'connecting' | 'loading' | 'ready' | 'live' | 'buffering' | 'error',
  error: string,
  diagnostics: {
    engine: string,
    dimensions: string,
    currentTime: number,
    duration: number,
    readyState: number,
    networkStateLabel: string,
    bufferedSeconds: number,
  }
}
```

## Session Teardown

- Clicking **Disconnect** unmounts `<video>`, closes `RTCPeerConnection`, and sends `DELETE` to the WHEP `Location` session URL.
- A `pagehide` listener also triggers WHEP session cleanup if the browser tab is closed abruptly.
