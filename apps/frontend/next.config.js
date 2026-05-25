/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  reactStrictMode: true,

  // Allow Next.js <Image> to load files from MinIO (presigned URLs).
  // Restricted to the specific MinIO host — do not use wildcards.
  images: {
    remotePatterns: [
      {
        // Local dev: MinIO on host port 9000
        protocol: "http",
        hostname: "localhost",
        port: "9000",
        pathname: "/**",
      },
      {
        // Local dev alternative: 127.0.0.1
        protocol: "http",
        hostname: "127.0.0.1",
        port: "9000",
        pathname: "/**",
      },
    ],
  },

  // Forward API requests to backend — env-driven, no hardcoding
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"}/api/:path*`,
      },
    ];
  },

  // Security headers
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          // X-Frame-Options: DENY prevents this app from being embedded in
          // external iframes (clickjacking protection). It does NOT affect
          // our ability to embed external content (e.g. MinIO PDFs) in <object>
          // or <img> tags within our own pages.
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        ],
      },
    ];
  },
};

module.exports = nextConfig;
