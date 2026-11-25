import { getInvitation } from "@/lib/api";
import { ogImage, ogSize } from "@/lib/og";
import { previewPhoto } from "@/lib/photo";

export const size = ogSize;
export const contentType = "image/png";
export const alt = "Invitation eventAfrik";

export default async function Image({ params }: { params: Promise<{ token: string }> }) {
  const e = (await getInvitation((await params).token)).event;
  return ogImage(e, e.photo_ver > 0 ? await previewPhoto(e.slug) : null);
}
