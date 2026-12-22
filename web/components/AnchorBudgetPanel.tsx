"use client";
import { useEffect, useState } from "react";
import { useIdentity } from "@/components/AuthGate";
import { Button } from "@/components/ui/button";
import { workspaceRequest } from "@/lib/workspace";

type Budget = {
  day: string; limits_configured: boolean; signed_transactions: number; reserved_fee_wei: string;
  wallet_available: boolean; balance_wei: string | null; balance_low: boolean; daily_limit_reached: boolean;
  limits: { max_gas_price_wei: string; max_transaction_fee_wei: string; daily_transaction_limit: number; daily_fee_budget_wei: string; min_balance_wei: string };
};
export function AnchorBudgetPanel() {
  const identity = useIdentity(); const allowed = identity?.role === "admin" || identity?.role === "operator";
  const [data, setData] = useState<Budget>(); const [error, setError] = useState(""); const [reload, setReload] = useState(0);
  useEffect(() => {
    if (!allowed) return;
    const controller = new AbortController(); setError("");
    workspaceRequest<Budget>("/api/anchor/budget", "GET", undefined, controller.signal).then(setData).catch(e => { if (!controller.signal.aborted) setError(e.message); });
    return () => controller.abort();
  }, [allowed, reload]);
  if (!allowed) return null;
  return <section aria-label="Anchor spending protection" className="min-w-0 space-y-4 rounded-xl border bg-card p-5">
    <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="text-3xl">Anchor spending protection</h2><Button variant="outline" onClick={() => setReload(v => v + 1)}>Refresh chain budget</Button></div>
    <p className="text-sm leading-relaxed text-muted-foreground">Each signed transaction reserves its maximum execution fee. Retries reuse the saved transaction; failed transactions retain their reservation. Accounting resets at UTC midnight.</p>
    {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    {!data && !error && <p role="status" className="text-sm">Loading chain budget…</p>}
    {data && <>
      {!data.limits_configured && <p className="rounded-lg border bg-background p-3 text-sm">New paid signatures are disabled until all chain fee limits are configured. Explicit local development exemption is separate.</p>}
      {!data.wallet_available && <p className="text-sm text-muted-foreground">Wallet observations are unavailable or stale. Check the worker and RPC connection.</p>}
      {data.balance_low && <p role="alert" className="text-sm text-destructive">The wallet balance is below its configured reserve.</p>}
      {data.daily_limit_reached && <p role="status" className="text-sm text-primary">The daily transaction quota or fee budget has been reached.</p>}
      <dl className="grid min-w-0 gap-3 sm:grid-cols-2">{[
        ["Signed transactions today", `${data.signed_transactions} / ${data.limits.daily_transaction_limit}`],
        ["Reserved execution fees · wei", data.reserved_fee_wei], ["Daily execution fee ceiling · wei", String(data.limits.daily_fee_budget_wei)],
        ["Wallet balance · wei", data.balance_wei ?? "Not available"], ["Per transaction ceiling · wei", String(data.limits.max_transaction_fee_wei)],
        ["Gas price ceiling · wei per gas", String(data.limits.max_gas_price_wei)],
      ].map(([label, value]) => <div key={label} className="min-w-0 rounded-lg border bg-background p-3"><dt className="text-xs text-muted-foreground">{label}</dt><dd className="mt-2 break-all text-sm font-semibold">{value}</dd></div>)}</dl>
      <p className="text-xs text-muted-foreground">UTC day · {data.day}. Reservations are conservative holds, rather than measured transaction costs. Networks with additional fee components need their own accounting policy.</p>
    </>}
  </section>;
}
