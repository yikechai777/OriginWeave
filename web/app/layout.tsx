import type { Metadata } from "next";
import { SiteLanguageProvider } from "@/components/SiteLanguage";
import { siteLocale } from "@/lib/site-locale";
import "./globals.css";
import "./fonts.css";
import "./edition.css";
import "./brand.css";

// `metadataBase` is read at SSR time on the server side, so we use a plain
// env var (not NEXT_PUBLIC_*). Falls through to NEXT_PUBLIC_SITE_URL if a
// dedicated SITE_URL isn't set, since they typically match.
const SITE_URL =
  process.env.SITE_URL ??
  process.env.NEXT_PUBLIC_SITE_URL ??
  "http://localhost:3030";

const siteName = "OriginWeave";
const title = "OriginWeave — The Digital Product Passport Infrastructure";
const description =
  "Create and explore digital product passports for product identity, traceability, documented evidence and circularity.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: title,
    template: "%s · OriginWeave",
  },
  description,
  applicationName: siteName,
  openGraph: {
    type: "website",
    siteName,
  },
  twitter: {
    card: "summary_large_image",
  },
};

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const locale = await siteLocale();
  return (
    <html
      lang={locale}
      dir="ltr"
      className="h-full antialiased"
    >
      <body className="min-h-full flex flex-col bg-background text-foreground">
        <SiteLanguageProvider locale={locale}>{children}</SiteLanguageProvider>
      </body>
    </html>
  );
}
