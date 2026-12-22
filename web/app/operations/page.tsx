import type { Metadata } from "next";
import { SiteLayout } from "@/components/SiteLayout";
import { OperationsPanel } from "@/components/OperationsPanel";
import { AuthGate } from "@/components/AuthGate";

export const metadata: Metadata = {
  title: "Operations",
  description: "Anchor passport snapshots and issue supplier credentials in OriginWeave.",
};

export default function OperationsPage() {
  return (
    <SiteLayout current="/operations">
      <AuthGate>
      <header className="brand-page-heading border-b">
        <p className="mb-3 text-xs font-semibold uppercase tracking-widest text-primary">Passport operations</p>
        <h1 className="text-5xl sm:text-6xl">Evidence and provenance</h1>
        <p className="mt-4 max-w-2xl leading-relaxed text-muted-foreground">
          Select a published passport to anchor its current snapshot or issue a signed supplier credential.
          The resulting evidence is available in the passport’s regulator view.
        </p>
      </header>
      <div className="px-5 py-8 lg:px-10"><OperationsPanel /></div>
      </AuthGate>
    </SiteLayout>
  );
}
