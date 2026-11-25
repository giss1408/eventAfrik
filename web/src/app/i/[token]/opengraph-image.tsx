import { getInvitation } from "@/lib/api";
import { ogImage, ogSize } from "@/lib/og";

export const size = ogSize;
export const contentType = "image/png";
export const alt = "Invitation eventAfrik";

export default async function Image({ params }: { params: Promise<{ token: string }> }) {
  return ogImage((await getInvitation((await params).token)).event);
}
