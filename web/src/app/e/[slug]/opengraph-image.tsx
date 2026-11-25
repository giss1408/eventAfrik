import { getEvent } from "@/lib/api";
import { ogImage, ogSize } from "@/lib/og";

export const size = ogSize;
export const contentType = "image/png";
export const alt = "Invitation eventAfrik";

export default async function Image({ params }: { params: Promise<{ slug: string }> }) {
  return ogImage(await getEvent((await params).slug));
}
