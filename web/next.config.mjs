/** @type {import('next').NextConfig} */
const origins = (process.env.ALLOWED_ORIGINS || "").split(",").map((s) => s.trim()).filter(Boolean);

export default {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  // Server actions refuse a request whose Origin is not the site itself; list extra public hostnames here (comma separated).
  experimental: { serverActions: { allowedOrigins: origins, bodySizeLimit: "100kb" } },
};
