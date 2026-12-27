"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { Operator } from "../lib/ops-types";

const NAV_ITEMS = [
  { href: "/ops", label: "Overview" },
  { href: "/ops/inbox", label: "NDR Inbox" },
  { href: "/ops/analytics", label: "Analytics" },
];

export function OpsShell({
  children,
}: {
  children: (operator: Operator) => React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [operator, setOperator] = useState<Operator | null>(null);
  const [loading, setLoading] = useState(true);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;
    async function checkSession() {
      try {
        const res = await fetch("/api/ops/auth/me", { cache: "no-store" });
        if (res.status === 401) {
          router.replace("/login");
          return;
        }
        if (!res.ok) throw new Error("Session check failed");
        const data = await res.json();
        if (!cancelled) {
          setOperator(data.operator);
          setLoading(false);
        }
      } catch {
        if (!cancelled) {
          router.replace("/login");
        }
      }
    }
    checkSession();
    return () => {
      cancelled = true;
    };
  }, [router]);

  async function handleLogout() {
    await fetch("/api/ops/auth/logout", { method: "POST" });
    router.replace("/login");
  }

  if (loading || !operator) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-600">
        <div className="rounded-lg border border-slate-200 bg-white px-6 py-4 text-sm shadow-sm">
          Verifying operator session...
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 md:flex">
      <aside className="bg-[#0B1528] text-slate-100 md:flex md:w-64 md:flex-col md:justify-between">
        <div>
          <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-sky-400">
                Dellivery Ops
              </div>
              <div className="text-base font-semibold text-white">
                NDR Rescue Console
              </div>
            </div>
            <button
              type="button"
              onClick={() => setMenuOpen((v) => !v)}
              className="rounded border border-slate-700 px-2.5 py-1 text-xs text-slate-200 md:hidden"
            >
              Menu
            </button>
          </div>
          <nav className={`${menuOpen ? "block" : "hidden"} space-y-1 px-3 py-4 md:block`}>
            {NAV_ITEMS.map((item) => {
              const active =
                item.href === "/ops"
                  ? pathname === "/ops"
                  : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMenuOpen(false)}
                  className={`block rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                    active
                      ? "bg-sky-600 text-white"
                      : "text-slate-300 hover:bg-slate-800/80 hover:text-white"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>

        <div
          className={`${menuOpen ? "block" : "hidden"} border-t border-slate-800 px-4 py-4 md:block`}
        >
          <div className="text-xs text-slate-400">Signed in as</div>
          <div className="mt-0.5 text-sm font-medium text-white">
            {operator.display_name}
          </div>
          <div className="text-xs text-slate-400">
            @{operator.username} · {operator.role}
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="mt-3 w-full rounded-md border border-slate-700 bg-slate-800/70 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
          >
            Sign out
          </button>
        </div>
      </aside>

      <main className="flex-1 overflow-x-hidden">
        <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
          {children(operator)}
        </div>
      </main>
    </div>
  );
}
