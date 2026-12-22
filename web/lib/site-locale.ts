import "server-only";
import { cookies } from "next/headers";
import { copyFor } from "./site-copy";

export async function siteLocale() {
  return (await cookies()).get("originweave-language")?.value === "en" ? "en" : "zh";
}

export async function siteCopy() {
  return copyFor(await siteLocale());
}
