import { getCalendar } from "@/lib/api";

export async function GET(_req: Request, { params }: { params: Promise<{ slug: string }> }) {
  const slug = (await params).slug;
  if (!/^[A-Za-z0-9_-]{4,24}$/.test(slug)) return new Response("Not found", { status: 404 });
  const body = await getCalendar(slug);
  return new Response(body, { headers: { "content-type": "text/calendar; charset=utf-8", "content-disposition": `attachment; filename="${slug}.ics"` } });
}
