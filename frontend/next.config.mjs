const demo = process.env.NODE_ENV === "development" && process.env.NEXT_PUBLIC_WORKSPACE_DEMO === "1";
const cpanelBuild = process.env.FIREPLOY_CPANEL_BUILD === "1";

/** @type {import('next').NextConfig} */
const nextConfig = {
  ...(demo ? { distDir: ".next-demo" } : {}),
  ...(cpanelBuild ? { output: "standalone" } : {}),
  skipTrailingSlashRedirect: true,
  skipProxyUrlNormalize: true,
  async rewrites() {
    if (demo) return [];
    const backend = (process.env.DJANGO_API_ORIGIN || "http://127.0.0.1:8000").replace(/\/+$/, "");
    return [
      { source: "/api/auth/:path*", destination: `${backend}/api/auth/:path*` },
      { source: "/api/:path*", destination: `${backend}/api/:path*/` },
      { source: "/accounts/:path*", destination: `${backend}/accounts/:path*/` },
    ];
  },
  ...(cpanelBuild ? {} : {
    turbopack: {
      rules: {
        "*.css": {
          loaders: ["@tailwindcss/turbopack"],
          as: "*.css",
        },
      },
    },
  }),
};

export default nextConfig;
