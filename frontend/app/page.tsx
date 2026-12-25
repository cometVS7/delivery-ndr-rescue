export const dynamic = "force-dynamic";

async function backendOnline() {
  try {
    const response = await fetch(new URL("/health", process.env.API_BASE_URL ?? "http://127.0.0.1:8000"), {
      cache: "no-store", signal: AbortSignal.timeout(3000),
    });
    return response.ok && (await response.json()).status === "ok";
  } catch {
    return false;
  }
}

export default async function Home() {
  const online = await backendOnline();
  return <main className="mx-auto max-w-3xl px-8 py-24">
    <h1 className="text-4xl font-semibold tracking-tight">Delivery NDR Rescue</h1>
    <p className="mt-6 text-slate-600">Delivery exception management</p>
    <p className="mt-8 border-t pt-4">Backend connection: {online ? "online" : "unavailable"}</p>
  </main>;
}
