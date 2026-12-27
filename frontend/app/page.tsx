import Link from "next/link";

export const dynamic = "force-dynamic";

async function backendOnline() {
  try {
    const response = await fetch(
      new URL("/health", process.env.API_BASE_URL ?? "http://127.0.0.1:8000"),
      {
        cache: "no-store",
        signal: AbortSignal.timeout(3000),
      },
    );
    return response.ok && (await response.json()).status === "ok";
  } catch {
    return false;
  }
}

export default async function Home() {
  const online = await backendOnline();
  return (
    <main className="flex min-h-screen items-center justify-center bg-[#0B1528] px-6 py-16">
      <div className="w-full max-w-xl rounded-xl border border-slate-800 bg-white p-8 shadow-xl">
        <div className="text-xs font-semibold uppercase tracking-wider text-sky-700">
          Dellivery Last-Mile Operations
        </div>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-900">
          Delivery NDR Rescue
        </h1>
        <p className="mt-3 text-sm text-slate-600">
          Multilingual failed-COD exception resolution, TMS-verified write-backs, and live human operator takeover.
        </p>

        <div className="mt-6 flex flex-wrap items-center gap-3">
          <Link
            href="/ops"
            className="rounded-md bg-[#0B1528] px-4 py-2.5 text-sm font-medium text-white hover:bg-slate-800"
          >
            Open Operations Console
          </Link>
          <Link
            href="/login"
            className="rounded-md border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Operator Sign In
          </Link>
        </div>

        <div className="mt-8 flex items-center justify-between border-t border-slate-200 pt-4 text-xs text-slate-600">
          <span>Backend API Status</span>
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 font-medium ${
              online
                ? "bg-emerald-100 text-emerald-800"
                : "bg-rose-100 text-rose-800"
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                online ? "bg-emerald-600" : "bg-rose-600"
              }`}
            />
            {online ? "online" : "unavailable"}
          </span>
        </div>
      </div>
    </main>
  );
}
