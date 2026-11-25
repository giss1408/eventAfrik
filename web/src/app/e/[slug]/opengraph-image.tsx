import { getEvent } from "@/lib/api";
import { ogImage, ogSize } from "@/lib/og";
import { previewPhoto } from "@/lib/photo";

export const size = ogSize;
export const contentType = "image/png";
export const alt = "Invitation eventAfrik";

export default async function Image({ params }: { params: Promise<{ slug: string }> }) {
  const slug = (await params).slug;
  const e = await getEvent(slug);
  return ogImage(e, e.photo_ver > 0 ? await previewPhoto(slug) : null);
}
