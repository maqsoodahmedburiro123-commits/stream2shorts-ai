/** @type {import('next').NextConfig} */
const API = process.env.API_PROXY_URL || 'http://localhost:8000';

const nextConfig = {
  reactStrictMode: true,
  async rewrites() {
    return [
      { source: '/api/:path*', destination: `${API}/api/:path*` },
      { source: '/healthz', destination: `${API}/healthz` },
    ];
  },
};

export default nextConfig;
