import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig(({ mode, command }) => {
  const env = loadEnv(mode, process.cwd(), ['CAMPUS_', 'VITE_'])
  const target = env.CAMPUS_API?.trim()
  const origin = env.VITE_API_URL?.trim()
  const vercelBuild = command === 'build' && process.env.VERCEL === '1'
  if (vercelBuild && !origin) throw new Error('Set VITE_API_URL to your Render HTTPS origin.')
  if (origin) {
    const url = new URL(origin)
    if (
      !['http:', 'https:'].includes(url.protocol) ||
      url.username ||
      url.password ||
      !['/', '/api', '/api/'].includes(url.pathname) ||
      url.search ||
      url.hash ||
      (vercelBuild && url.protocol !== 'https:')
    ) {
      throw new Error('VITE_API_URL must be an API origin without credentials. Use HTTPS on Vercel.')
    }
  }
  const proxy = target ? { '/api': { target } } : undefined
  return {
    plugins: [react(), tailwindcss()],
    server: { proxy },
    preview: { proxy },
  }
})
