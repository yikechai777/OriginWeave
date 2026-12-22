import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  turbopack: { root: __dirname },
  outputFileTracingRoot: __dirname,
  async rewrites() {
    if (process.env.NEXT_PUBLIC_API_BASE_URL !== "/passport-api") return [];
    const api = new URL(process.env.API_BASE_URL ?? "http://127.0.0.1:8080").origin;
    return ["/api", "/01"].map((prefix) => ({
      source: `/passport-api${prefix}/:path*`,
      destination: `${api}${prefix}/:path*`,
    }));
  },
};

export default nextConfig;
