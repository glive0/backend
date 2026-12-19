import fs from 'node:fs'
import path from 'node:path'
import { defineConfig } from 'vite'

function readMediaMtxAuthHeader(): string {
  let user = (process.env.MEDIAMTX_PUBLISH_USERNAME || '').trim()
  let pass = (process.env.MEDIAMTX_PUBLISH_PASSWORD || '').trim()
  if (!user && !pass) {
    const envPath = path.resolve(__dirname, '../../../deploy/dev/.env')
    if (fs.existsSync(envPath)) {
      for (const raw of fs.readFileSync(envPath, 'utf-8').split(/\r?\n/)) {
        const line = raw.trim()
        if (!line || line.startsWith('#') || !line.includes('=')) continue
        const [k, ...rest] = line.split('=')
        const v = rest.join('=').trim().replace(/^['"]|['"]$/g, '')
        if (k.trim() === 'MEDIAMTX_PUBLISH_USERNAME') user = v
        if (k.trim() === 'MEDIAMTX_PUBLISH_PASSWORD') pass = v
      }
    }
  }
  const token = Buffer.from(`${user || 'publisher'}:${pass}`).toString('base64')
  return `Basic ${token}`
}

export default defineConfig({
  server: {
    host: '127.0.0.1',
    port: 5174,
    proxy: {
      '/whip-proxy': {
        target: 'http://127.0.0.1:8889',
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/whip-proxy/, ''),
        headers: {
          Authorization: readMediaMtxAuthHeader(),
        },
        configure: (proxy) => {
          proxy.on('proxyRes', (proxyRes) => {
            if (!proxyRes.headers.link) {
              proxyRes.headers.link = ''
            }
            const loc = proxyRes.headers.location
            if (typeof loc === 'string' && loc.startsWith('/') && !loc.startsWith('/whip-proxy/')) {
              proxyRes.headers.location = `/whip-proxy${loc}`
            }
          })
        },
      },
    },
  },
})
