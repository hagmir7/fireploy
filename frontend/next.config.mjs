import { locales } from "./lib/i18n/routing.mjs";

const demo = process.env.NODE_ENV === "development" && process.env.NEXT_PUBLIC_WORKSPACE_DEMO === "1";
const cpanelBuild = process.env.FIREPLOY_CPANEL_BUILD === "1";
const localePrefixes = locales.join("|");

/** @type {import('next').NextConfig} */
const nextConfig = {
  ...(demo ? { distDir: ".next-demo" } : {}),
  ...(cpanelBuild ? { output: "standalone" } : {}),
  skipTrailingSlashRedirect: true,
  async redirects() {
    return [{ source: "/en/:path*", destination: "/:path*", permanent: true }];
  },
  async rewrites() {
    const backend = (process.env.DJANGO_API_ORIGIN || "http://127.0.0.1:8000").replace(/\/+$/, "");
    return [
      { source: "/", destination: "/en" },
      {
        source: `/:englishPath((?!(?:${localePrefixes})(?:/|$)|api|accounts|_next)[^.]+)`,
        destination: "/en/:englishPath",
      },
      ...(demo ? [] : [
        { source: "/api/auth/:path*", destination: `${backend}/api/auth/:path*` },
        { source: "/api/:path*", destination: `${backend}/api/:path*/` },
        { source: "/accounts/:path*", destination: `${backend}/accounts/:path*/` },
      ]),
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
