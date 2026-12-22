"use client";
import { useSiteCopy } from "@/components/SiteLanguage";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ArrowRight, LockKeyhole } from "lucide-react";
import { ModularBlockPattern } from "@/components/ModularBlockPattern";
import { AccountPanel, type Identity } from "@/components/AccountPanel";
import { PUBLIC_API_BASE_URL } from "@/lib/api";

import { Button } from "@/components/ui/button";

const SessionContext = createContext<Identity | null>(null);
export const useIdentity = () => useContext(SessionContext);


export function AuthGate({
  children,
  roles = ["admin", "operator", "issuer"],
  intent = "operations",
}: {
  children: ReactNode;
  roles?: string[];
  intent?: "create" | "operations";
}) {
  const ui = useSiteCopy();
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<Identity | null>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${PUBLIC_API_BASE_URL}/api/auth/me`, {
      credentials: "include", cache: "no-store", signal: controller.signal,
    }).then(async (res) => setUser(res.ok ? await res.json() : null))
      .catch(() => { if (!controller.signal.aborted) setUser(null); });
    return () => controller.abort();
  }, []);

  function authenticated(identity: Identity) {
    setUser(identity);
    router.refresh();
  }

  async function logout() {
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`${PUBLIC_API_BASE_URL}/api/auth/logout`, { method: "POST", credentials: "include" });
      if (!response.ok && response.status !== 401) throw new Error(ui("Could not sign out"));
      setUser(null);
      router.refresh();
    } catch { setError(ui("Could not sign out. Try again.")); }
    finally { setBusy(false); }
  }

  if (user === undefined) return (
    <div className="mx-5 my-8 rounded-2xl border bg-card p-8 text-sm text-muted-foreground lg:mx-10" role="status">
      {ui("Opening your workspace…")}
    </div>
  );

  if (!user) return (
    <section aria-label={ui("OriginWeave account")} className="auth-sheet">
      <aside className="auth-art">
        <p className="brand-eyebrow">{ui("OriginWeave workspace")}</p>
        <h2>{ui("Give every product a digital identity.")}</h2>
        <ModularBlockPattern variant="identity" />
        <Link href="/products" className="brand-text-link">{ui("Explore sample passports ↗")}</Link>
      </aside>
      <div className="auth-form">
        <AccountPanel onAuthenticated={authenticated} />
        <div className="mt-7 flex items-center gap-2 border-t pt-4 text-xs text-muted-foreground">
          <LockKeyhole aria-hidden size={14} /><span>{ui("Only verified accounts can create and publish passports.")}</span>
        </div>
      </div>
    </section>
  );

  const consoleLinks = [
    { href: "/workspace", label: ui("My workspace") },
    { href: "/create", label: ui("Create a passport") },
    ...(["admin", "operator", "issuer"].includes(user.role) ? [{ href: "/operations", label: ui("Operations") }] : []),
    { href: "/reviews", label: ui("Reviews") },
    { href: "/account", label: ui("Account security") },
  ];
  return (
    <SessionContext.Provider value={user}><div className="console-shell">
      <div className="console-rail">
        <span><span className="font-semibold">{user.username}</span><span className="ms-2 text-muted-foreground">{user.role === "member" ? ui("Product account") : user.role}</span></span>
        <nav aria-label={ui("OriginWeave workspace")}>
          {consoleLinks.map(({href, label}) => (
            <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined}>{label}</Link>
          ))}
          <Button variant="outline" disabled={busy} onClick={logout}>{ui("Sign out")}</Button>
        </nav>
      </div>
      {error && <p role="alert" className="mx-5 mb-4 text-sm text-destructive lg:mx-10">{error}</p>}
      {!user.email_verified ? <section className="mx-5 mb-8 max-w-xl rounded-xl border bg-card p-6 sm:p-8 lg:mx-10"><AccountPanel user={user} onAuthenticated={authenticated} /></section> : roles.includes(user.role) ? <div key={user.username}>{children}</div> : (
        <section className="mx-5 mb-8 rounded-xl border bg-card p-6 sm:p-8 lg:mx-10">
          <LockKeyhole aria-hidden className="mb-4 text-primary" size={24} />
          <h2 className="text-3xl">{intent === "operations" ? ui("Operations access") : ui("Product creation access")}</h2>
          <p className="mt-3 max-w-xl text-sm leading-relaxed text-muted-foreground">
            {user.role === "member" ? ui("Your account is ready to create product passports. Anchoring and supplier signing require additional permissions from an administrator.") :
              ui("Your account needs additional permissions from an administrator to use this workspace.")}
          </p>
          <Link href={user.role === "member" ? "/create" : "/products"} className="forest-bg mt-5 inline-flex items-center gap-2 rounded-lg px-4 py-2.5 text-sm font-semibold">
            {user.role === "member" ? ui("Create a passport") : ui("Explore passports")} <ArrowRight aria-hidden size={16} />
          </Link>
        </section>
      )}
    </div></SessionContext.Provider>
  );
}

