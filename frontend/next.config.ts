import type { NextConfig } from "next";

// All API, media and storefront traffic is proxied to the FastAPI backend,
// so the browser only talks to one origin (no CORS, token stays same-origin).
const BACKEND_URL = process.env.DROPAI_BACKEND_URL ?? "http://127.0.0.1:8000";

// GitHub Pages build: static files under /<repo>, no proxy (the browser calls the backend directly).
const PAGES_BASE_PATH = process.env.PAGES_BASE_PATH;

const turbopack: NextConfig["turbopack"] = {
  rules: {
    "*.css": {
      loaders: ["@tailwindcss/turbopack"],
      as: "*.css",
    },
  },
};

const nextConfig: NextConfig =
  PAGES_BASE_PATH !== undefined
    ? {
        output: "export",
        basePath: PAGES_BASE_PATH,
        trailingSlash: true,
        images: { unoptimized: true },
        env: { NEXT_PUBLIC_BASE_PATH: PAGES_BASE_PATH },
        turbopack,
      }
    : {
        // Agent tasks such as video rendering or product research can take several minutes;
        // the default rewrite proxy timeout (30 s) would cut the response off.
        experimental: {
          proxyTimeout: 10 * 60 * 1000,
        },
        turbopack,
        async rewrites() {
          return [
            { source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` },
            { source: "/media/:path*", destination: `${BACKEND_URL}/media/:path*` },
            { source: "/store/:path*", destination: `${BACKEND_URL}/store/:path*` },
          ];
        },
      };

export default nextConfig;
