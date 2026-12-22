import { DPPPage, passportMetadata } from "@/components/DPPPage";

export async function generateMetadata({ params, searchParams }: {
  params: Promise<{ gtin: string }>;
  searchParams: Promise<{ lang?: string }>;
}) {
  return passportMetadata(await params, (await searchParams).lang);
}

export default async function Page({
  params,
  searchParams,
}: {
  params: Promise<{ gtin: string }>;
  searchParams: Promise<{ view?: string; lang?: string }>;
}) {
  const { gtin } = await params;
  const { view, lang } = await searchParams;
  return <DPPPage params={{ gtin }} view={view} lang={lang} />;
}
