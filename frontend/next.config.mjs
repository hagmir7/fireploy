/** @type {import('next').NextConfig} */
const nextConfig = {
  skipTrailingSlashRedirect: true,
  skipProxyUrlNormalize: true,
  skipProxyUrlNormalize: true,
  async rewrites() {
    const backend = (process.env.DJANGO_API_ORIGIN || "http://127.0.0.1:8000").replace(/\/+$/, "");
    return [
      { source: "/api/auth/:path*", destination: `${backend}/api/auth/:path*` },
      { source: "/api/:path*", destination: `${backend}/api/:path*/` },
      { source: "/accounts/:path*", destination: `${backend}/accounts/:path*/` },
    ];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
