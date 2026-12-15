import type { NextConfig } from "next";

const apiUrl = process.env.ABOARD_API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  // Browser actions (approve/reject) go through this proxy, so the
  // daemon itself needs no CORS surface.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }];
  },
};

export default nextConfig;
