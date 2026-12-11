import { cookies } from "next/headers";
import { SESSION_COOKIE, isDemo } from "@/lib/anonymizer-api";

export const dynamic = "force-dynamic";

/**
 * Download of a finished playground export (GET /v1/playground/datasets/{id}/export/csv). Streams the file
 * through, so a large export is never held in memory; the session token stays on the server.
 */
export async function GET(_: Request, { params }: { params: Promise<{ id: string }> }) {
  if (isDemo()) return new Response("Demo mode: no exports.\n", { status: 404 });
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) return new Response("Not signed in.\n", { status: 401 });
  const { id } = await params;
  const res = await fetch(`${process.env.ANONYMIZER_API_URL!.replace(/\/$/, "")}/v1/playground/datasets/${encodeURIComponent(id)}/export/csv`,
    { headers: { Authorization: `Bearer ${token}` }, cache: "no-store" });
  if (!res.ok || !res.body) {
    let detail = `OpenAnonymizer API ${res.status}`;
    try { const b = await res.json(); if (typeof b.detail === "string") detail = b.detail; } catch { /* keep generic */ }
    return new Response(detail, { status: res.status });
  }
  const headers = new Headers({ "Content-Type": "text/csv; charset=utf-8", "Cache-Control": "no-store" });
  for (const h of ["content-disposition", "content-length"]) {
    const v = res.headers.get(h);
    if (v) headers.set(h, v);
  }
  return new Response(res.body, { headers });
}
