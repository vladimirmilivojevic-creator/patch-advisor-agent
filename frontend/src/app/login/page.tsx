"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import ApiStatus from "@/components/ApiStatus";
import { Button, ErrorBox } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { DEMO_ORGS, DEMO_PASSWORD } from "@/lib/demo";
import { ROLE_LABEL } from "@/lib/format";

const ROLE_BUTTON = { analyst: "Analyst", approver: "Approver", auditor: "Auditor" } as const;

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const signIn = async (address: string, secret: string, next = "/") => {
    setBusy(true);
    setError(null);
    try {
      await login(address, secret);
      router.replace(next);
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  };

  return (
    <main className="mx-auto grid min-h-screen max-w-6xl items-center gap-10 px-6 py-12 lg:grid-cols-[1fr_1.1fr]">
      <section>
        <div className="mb-5 inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-800 ring-1 ring-indigo-200">
          Least-privilege LLM agent · human approval gate
        </div>
        <h1 className="text-4xl font-semibold tracking-tight text-slate-900">Patch Advisor Agent</h1>
        <p className="mt-4 text-slate-600">
          An LLM agent reads an endpoint inventory and today&apos;s vulnerability feed through three read-only tools and
          proposes a patch plan as structured output. It has <strong>no deploy tool</strong>: every deployment waits for
          a change approver, and only an approval runs <code>deploy_patch</code>.
        </p>
        <ul className="mt-6 space-y-2 text-sm text-slate-600">
          <li>• Secrets and emails are redacted before any model call; every tool call is logged.</li>
          <li>• Evals: 15 labelled scenarios, agent vs a CVSS + KEV rules baseline, checked in CI.</li>
          <li>• Demo mode replays recorded model responses: no API key, same result every time.</li>
          <li>• Simulated data: two fictional companies, made-up advisory IDs. Resets every night.</li>
        </ul>
        <div className="mt-6">
          <ApiStatus />
        </div>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-slate-900">Try it: pick an organization and a role</h2>
        <p className="mt-1 text-sm text-slate-500">
          Start as the analyst, run the agent, then switch to the approver (menu at the top right).
        </p>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          {DEMO_ORGS.map((org) => (
            <div key={org.slug} className="rounded-xl border border-slate-200 p-3">
              <div className="font-medium text-slate-900">{org.name}</div>
              <div className="mt-0.5 text-xs text-slate-500">{org.blurb}</div>
              <div className="mt-3 space-y-2">
                {org.users.map((user) => (
                  <button
                    key={user.email}
                    disabled={busy}
                    onClick={() => signIn(user.email, DEMO_PASSWORD, user.role === "approver" ? "/approvals" : "/")}
                    className="w-full rounded-lg border border-slate-200 px-3 py-2 text-left transition hover:border-indigo-600 hover:bg-indigo-50/40 disabled:opacity-60"
                    title={user.does}
                  >
                    <div className="text-sm font-medium text-slate-900">
                      Log in as {ROLE_BUTTON[user.role]}
                      <span className="sr-only"> ({org.name})</span>
                    </div>
                    <div className="text-xs text-slate-500">
                      {user.name} · {ROLE_LABEL[user.role]}
                    </div>
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>

        <form
          className="mt-6 space-y-3 border-t border-slate-100 pt-5"
          onSubmit={(event) => {
            event.preventDefault();
            signIn(email, password);
          }}
        >
          <p className="text-xs text-slate-500">
            Or sign in by hand (every demo user has the password <code>{DEMO_PASSWORD}</code>):
          </p>
          <div className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
            <input
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              placeholder="Email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <input
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              placeholder="Password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <Button type="submit" disabled={busy}>
              Sign in
            </Button>
          </div>
          <ErrorBox error={error} />
        </form>
      </section>
    </main>
  );
}
