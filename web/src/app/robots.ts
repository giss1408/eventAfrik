import type { MetadataRoute } from "next";

// Invitations and receipts are private: nothing here is for search engines.
export default function robots(): MetadataRoute.Robots {
  return { rules: { userAgent: "*", disallow: "/" } };
}
