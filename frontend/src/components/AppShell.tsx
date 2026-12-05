"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";
import { DEMO_ORGS, DEMO_PASSWORD } from "@/lib/demo";
import { ROLE_LABEL } from "@/lib/format";
import { useApprovals } from "@/lib/hooks";
import { Loading } from "./ui";

const NAV = [
  { href: "/", label: "Overview" },
  { href: "/agent", label: "Run agent" },
  { href: "/runs", label: "Runs" },
  { href: "/approvals", label: "Approvals" },
  { href: "/fleet", label: "Fleet" },
  { href: "/audit", label: "Audit log" },
  { href: "/evals", label: "Evals" },
];

function PendingBadge() {
  const { data } = useApprovals();
  const pending = data?.reduce((sum, run) => sum + run.pending, 0) ?? 0;
  if (!pending) return null;
  return (
    <span
      className="ml-1.5 rounded-full bg-amber-100 px-1.5 text-xs font-semibold text-amber-800"
      data-testid="pending-count"
    >
      {pending}
    </span>
  );
}

/** Demo helper: switch to another role of the same organization in one click. */
function RoleSwitcher() {
  const { user, login } = useAuth();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const org = DEMO_ORGS.find((o) => o.slug === user?.org_slug);
  if (!user || !org) return null;
  return (
    <label className="flex items-center gap-1.5 text-xs text-slate-500">
      Switch role
      <select
        aria-label="Switch role"
        className="rounded-md border border-slate-300 bg-white px-1.5 py-1 text-xs text-slate-700"
        value={user.email}
        disabled={busy}
        onChange={async (event) => {
          setBusy(true);
          await login(event.target.value, DEMO_PASSWORD).finally(() => setBusy(false));
          router.refresh();
        }}
      >
        {org.users.map((u) => (
          <option key={u.email} value={u.email}>
            {ROLE_LABEL[u.role]} · {u.name}
          </option>
        ))}
      </select>
    </label>
  );
}

export default function AppShell({ children }: { children: React.ReactNode }) {
  const { user, loading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  if (loading || !user) return <Loading />;

  const isActive = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-7xl items-center gap-4 px-4">
          <Link href="/" className="flex shrink-0 items-center gap-2 font-semibold text-slate-900">
            <span className="grid h-7 w-7 place-items-center rounded-md bg-indigo-700 text-white">
              <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.2">
                <path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6l7-3z" />
                <path d="M9 12l2 2 4-4" />
              </svg>
            </span>
            Patch Advisor Agent
          </Link>
          <div className="ml-auto flex items-center gap-3 text-sm">
            <RoleSwitcher />
            <span className="hidden text-right leading-tight sm:block" data-testid="current-user">
              <span className="block font-medium text-slate-800">{user.name}</span>
              <span className="block text-xs text-slate-500">
                {ROLE_LABEL[user.role]} · {user.org_name}
              </span>
            </span>
            <button
              onClick={() => {
                logout();
                router.replace("/login");
              }}
              className="rounded-md px-2 py-1 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
            >
              Log out
            </button>
          </div>
        </div>
        <nav className="mx-auto flex max-w-7xl items-center gap-1 overflow-x-auto px-3 pb-2 text-sm">
          {NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={`rounded-md px-2.5 py-1.5 font-medium whitespace-nowrap ${
                isActive(item.href) ? "bg-indigo-50 text-indigo-800" : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              {item.label}
              {item.href === "/approvals" && <PendingBadge />}
            </Link>
          ))}
        </nav>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-8">{children}</main>
    </div>
  );
}
