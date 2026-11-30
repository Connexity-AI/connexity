import { resolve } from 'path';

/** @type {import('next').NextConfig} */
const nextConfig = {
  transpilePackages: ['@workspace/ui'],
  output: 'standalone', // still supports SSR and API routes
  // Let the client-proxy handler forward trailing-slash URLs verbatim to FastAPI
  // instead of Next.js 308-redirecting them away before the handler runs.
  skipTrailingSlashRedirect: true,
  // Another site must not frame the page where a person allows an assistant.
  headers: async () =>
    ['/connect', '/connect/'].map((source) => ({
      source,
      headers: [
        { key: 'X-Frame-Options', value: 'DENY' },
        { key: 'Content-Security-Policy', value: "frame-ancestors 'none'" },
      ],
    })),
  turbopack: {
    root: resolve(import.meta.dirname, '../../'), // anchor to frontend/ monorepo root
  },
};

export default nextConfig;
