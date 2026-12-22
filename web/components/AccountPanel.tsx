"use client";
import { useSiteCopy } from "@/components/SiteLanguage";

import { useEffect, useState, type FormEvent } from "react";
import { ArrowRight, Eye, EyeOff, Mail } from "lucide-react";
import { PUBLIC_API_BASE_URL } from "@/lib/api";
import { Button } from "@/components/ui/button";

export type Identity = { username: string; role: string; email: string | null; email_verified: boolean };
type Mode = "login" | "register" | "forgot" | "verify" | "reset" | "bind" | "resume";
const input = "h-12 w-full min-w-0 rounded-lg border bg-[#fffefa] px-3.5 text-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/10";
async function accountRequest(path: string, payload: object) {
  const response = await fetch(`${PUBLIC_API_BASE_URL}/api/auth/${path}`, {
    method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload), signal: AbortSignal.timeout(25000),
  });
  const body = await response.json().catch(() => ({ detail: "The account service is unavailable. Please try again." }));
  if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Please check the information you entered.");
  return body;
}

export function AccountPanel({ onAuthenticated, user }: { onAuthenticated: (identity: Identity) => void; user?: Identity }) {
  const ui = useSiteCopy();
  const [mode, setMode] = useState<Mode>(user ? "bind" : "login");
  const [challenge, setChallenge] = useState("");
  const [email, setEmail] = useState(user?.email ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [show, setShow] = useState(false);
  const [resendAt, setResendAt] = useState(0);
  const [expiresAt, setExpiresAt] = useState(0);
  const [restored, setRestored] = useState(false);
  const [clock, setClock] = useState(() => Date.now());
  const [delivery, setDelivery] = useState<{ mode: string; configured: boolean; queued: boolean }>();
  const storageKey = `originweave.account-flow.${user ? `user:${user.username}` : "guest"}`;

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${PUBLIC_API_BASE_URL}/api/auth/email/config`, { cache: "no-store", signal: controller.signal }).then(r => r.ok ? r.json() : undefined).then(setDelivery).catch(() => {});
    return () => controller.abort();
  }, []);
  useEffect(() => {
    if (mode !== "verify" && mode !== "reset") return;
    setClock(Date.now());
    const timer = window.setInterval(() => setClock(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [mode]);
  const resendSeconds = Math.max(0, Math.ceil((resendAt - clock) / 1000));
  const expirySeconds = Math.max(0, Math.ceil((expiresAt - clock) / 1000));
  const rememberChallenge = (result: { challenge_id: string; retry_after_seconds: number; expires_at: string }) => {
    setChallenge(result.challenge_id); setResendAt(Date.now() + result.retry_after_seconds * 1000); setExpiresAt(Date.parse(result.expires_at)); setClock(Date.now());
  };

  useEffect(() => {
    try {
      const saved = JSON.parse(sessionStorage.getItem(storageKey) ?? "null");
      if (saved && (saved.mode === "verify" || (!user && saved.mode === "reset")) &&
        typeof saved.email === "string" && typeof saved.challenge === "string" &&
        typeof saved.resendAt === "number" && typeof saved.expiresAt === "number") {
        setEmail(saved.email);
        if (saved.expiresAt > Date.now()) {
          setMode(saved.mode); setChallenge(saved.challenge); setResendAt(saved.resendAt); setExpiresAt(saved.expiresAt);
        } else {
          setMode(user ? "bind" : saved.mode === "reset" ? "forgot" : "resume");
          setMessage(ui("Your code has expired. Request another code to continue."));
        }
      }
    } catch { /* Storage may be unavailable; the resend entry remains usable. */ }
    setRestored(true);
  }, [storageKey, user]);

  useEffect(() => {
    if (!restored) return;
    try {
      if (mode === "verify" || mode === "reset") sessionStorage.setItem(storageKey, JSON.stringify({ mode, email, challenge, resendAt, expiresAt }));
      else sessionStorage.removeItem(storageKey);
    } catch { /* Account verification also works without browser storage. */ }
  }, [restored, mode, email, challenge, resendAt, expiresAt, storageKey]);

  function finish(identity: Identity) {
    try { sessionStorage.removeItem(storageKey); } catch { /* No stored secrets to clear. */ }
    onAuthenticated(identity);
  }
  const changeMode = (next: Mode) => { setMode(next); setError(""); setMessage(""); setShow(false); };
  const newPassword = mode === "register" || mode === "reset" || (mode === "verify" && !user);
  const titles: Record<Mode, string> = { login: ui("Welcome back."), register: ui("Create your account."), forgot: ui("Forgot your password?"), verify: ui("Check your inbox."), reset: ui("Choose a new password."), bind: ui("Verify your email."), resume: ui("Continue your registration.") };

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const data = new FormData(event.currentTarget);
    const password = String(data.get("password") ?? "");
    if (newPassword && password !== data.get("confirmation")) { setError(ui("The passwords don’t match.")); return; }
    setError(""); setMessage(""); setBusy(true);
    try {
      if (mode === "login") finish(await accountRequest("login", { username: data.get("username"), password }));
      else if (mode === "verify") finish(await accountRequest("email/verify", { challenge_id: challenge, code: data.get("code"), ...(!user && { password }) }));
      else if (mode === "reset") {
        await accountRequest("password/reset", { challenge_id: challenge, code: data.get("code"), password });
        setMode("login"); setMessage(ui("Password updated. Sign in with your new password."));
      } else {
        const result = await accountRequest(mode === "register" ? "register" : mode === "bind" ? "email/bind" : mode === "resume" ? "email/resend" : "password/forgot",
          mode === "register" ? { username: data.get("username"), email, password } : mode === "bind" ? { email, password } : { email });
        rememberChallenge(result);
        setMode(mode === "forgot" ? "reset" : "verify"); setMessage(result.message);
      }
    } catch (failure) { setError(failure instanceof TypeError ? ui("We couldn’t reach the service. Please try again.") : failure instanceof Error ? failure.message : ui("Unable to continue.")); }
    finally { setBusy(false); }
  }

  async function resend() {
    if (busy) return;
    if (Date.now() < resendAt) { setError(ui("Please wait a minute before requesting another code.")); return; }
    if (user && mode === "verify") { changeMode("bind"); setMessage(ui("Confirm your current password to send another code.")); return; }
    setBusy(true); setError("");
    try {
      const result = await accountRequest(mode === "reset" ? "password/forgot" : "email/resend", { email });
      rememberChallenge(result); setMessage(result.message);
    } catch (failure) { setError(failure instanceof Error ? failure.message : ui("Could not resend the code.")); }
    finally { setBusy(false); }
  }

  return <div>
    {!user && <div className="account-mode mb-7 grid grid-cols-2 rounded-md border bg-background p-1" aria-label={ui("Account action")}>
      {(["login", "register"] as const).map(action => <button key={action} type="button" disabled={busy} aria-pressed={mode === action}
        className="rounded px-3 py-2.5 text-sm font-semibold" onClick={() => changeMode(action)}>{action === "login" ? ui("Sign in") : ui("Create account")}</button>)}
    </div>}
    <Mail aria-hidden className="mb-3 text-primary" size={22} />
    <h2 className="text-[32px] leading-tight sm:text-[38px]">{titles[mode]}</h2>
    {delivery?.mode === "internal_test" && <div role="note" className="mt-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm leading-relaxed text-amber-950"><strong>{ui("Internal email testing")}</strong><p>{ui("Verification emails stay in the server’s test mailbox. They will not arrive in your personal inbox yet. Contact the site administrator to complete a test registration.")}</p></div>}
    {delivery && !delivery.configured && <p role="alert" className="mt-4 rounded-lg border p-3 text-sm text-destructive">{ui("Email delivery is unavailable. Existing verified accounts can still sign in.")}</p>}
    <p className="mb-6 mt-3 text-sm leading-relaxed text-muted-foreground">{mode === "verify" || mode === "reset" ? ui("Enter the 8-digit code sent to {email}. The code expires in 10 minutes.").replace("{email}", email) : mode === "bind" ? ui("Add an email and verify it before creating products or using operations. Your existing products stay with this account.") : mode === "resume" ? ui("Enter the email used when registering. We’ll send a new code so you can verify it and set your password.") : mode === "forgot" ? ui("We’ll email you a code to reset your password if this address has a verified account.") : mode === "register" ? ui("Verify your email to start creating product passports.") : ui("Sign in to continue to your OriginWeave workspace.")}</p>
    <form key={mode} onSubmit={submit} onChange={() => setError("")} className="space-y-4">
      <fieldset disabled={busy} className="min-w-0 space-y-4">
        {(mode === "login" || mode === "register") && <label className="grid gap-2 text-sm font-medium">{mode === "login" ? ui("Email or username") : ui("Username")}<input name="username" required maxLength={mode === "register" ? 128 : 254} pattern={mode === "register" ? "[^@]+" : undefined} title={mode === "register" ? ui("Choose a username without @") : undefined} autoComplete="username" autoCapitalize="none" spellCheck={false} className={input} /></label>}
        {(["register", "forgot", "bind", "resume"] as Mode[]).includes(mode) && <label className="grid gap-2 text-sm font-medium">{ui("Email")}<input name="email" type="email" required maxLength={254} autoComplete="email" autoCapitalize="none" spellCheck={false} value={email} onChange={e => setEmail(e.target.value)} className={input} /></label>}
        {(mode === "verify" || mode === "reset") && <label className="grid gap-2 text-sm font-medium">{ui("Verification code")}<input name="code" required inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{8}" maxLength={8} className={`${input} tracking-[.25em]`} /><span className="text-xs font-normal text-muted-foreground">{expirySeconds > 0 ? ui("Only the newest code works. Time remaining:") + " " + Math.floor(expirySeconds / 60) + ":" + String(expirySeconds % 60).padStart(2, "0") : ui("This code has expired. Request a new code below.")}</span></label>}
        {(mode !== "verify" || !user) && mode !== "forgot" && mode !== "resume" && <div className="space-y-2">
          <label className="grid gap-2 text-sm font-medium">{mode === "bind" ? ui("Current password") : newPassword ? ui("New password") : ui("Password")}
            <span className="relative"><input name="password" required type={show ? "text" : "password"} minLength={newPassword ? 12 : 1} maxLength={1024} autoComplete={newPassword ? "new-password" : "current-password"} className={`${input} pe-12`} />
              <button aria-label={show ? ui("Hide password") : ui("Show password")} aria-pressed={show} type="button" onClick={() => setShow(!show)} className="absolute inset-y-0 end-0 flex w-12 items-center justify-center text-muted-foreground">{show ? <EyeOff size={18} /> : <Eye size={18} />}</button></span>
          </label>{newPassword && <p className="text-xs text-muted-foreground">{ui("Use at least 12 characters.")}</p>}
        </div>}
        {newPassword && <label className="grid gap-2 text-sm font-medium">{ui("Confirm password")}<input name="confirmation" required type={show ? "text" : "password"} minLength={12} maxLength={1024} autoComplete="new-password" className={input} /></label>}
      </fieldset>
      {message && <p role="status" className="rounded-lg border border-primary/20 bg-primary/5 p-3 text-sm text-primary">{ui(message)}</p>}
      {error && <p role="alert" className="rounded-lg border border-destructive/20 p-3 text-sm text-destructive">{ui(error)}</p>}
      <Button type="submit" disabled={busy} className="h-12 w-full justify-between">{busy ? ui("Please wait…") : mode === "login" ? ui("Sign in") : mode === "register" || mode === "bind" || mode === "forgot" || mode === "resume" ? ui("Send verification code") : mode === "verify" ? ui("Verify email") : ui("Reset password")}<ArrowRight size={17} aria-hidden /></Button>
    </form>
    {mode === "login" && <div className="mt-5 flex flex-wrap gap-x-5 gap-y-3 text-sm font-semibold text-primary">
      <button type="button" disabled={busy} onClick={() => changeMode("forgot")} className="hover:underline">{ui("Forgot password?")}</button>
      <button type="button" disabled={busy} onClick={() => changeMode("resume")} className="hover:underline">{ui("Verify an existing registration")}</button>
    </div>}
    {(mode === "verify" || mode === "reset") && <><div className="mt-5 flex flex-wrap gap-5 text-sm font-semibold text-primary"><button disabled={busy || resendSeconds > 0} onClick={resend} className="disabled:cursor-not-allowed disabled:opacity-50">{resendSeconds > 0 ? ui("Resend in {n}s").replace("{n}", String(resendSeconds)) : ui("Resend code")}</button><button disabled={busy} onClick={() => changeMode(user ? "bind" : mode === "reset" ? "forgot" : "register")}>{ui("Use a different email")}</button></div><p className="mt-4 text-xs leading-relaxed text-muted-foreground">{delivery?.mode === "internal_test" ? ui("Ask the administrator to check the internal test mailbox.") : ui("Allow a minute for delivery and check your spam folder. If you resend, enter the newest code.")}</p></>}
    {(mode === "resume" || mode === "forgot") && <button type="button" disabled={busy} onClick={() => changeMode("login")} className="mt-5 text-sm font-semibold text-primary hover:underline">{ui("Back to sign in")}</button>}
    {mode === "register" && <p className="mt-5 text-xs leading-relaxed text-muted-foreground">{ui("Verified accounts can create their own product passports. Supplier signing and operations require separate authorization.")}</p>}
  </div>;
}
