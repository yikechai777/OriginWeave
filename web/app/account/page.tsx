import { SiteLayout } from "@/components/SiteLayout";
import { AuthGate } from "@/components/AuthGate";
import { AccountSettings } from "@/components/AccountSettings";

export const metadata = { title: "Account security", description: "Manage your password and active OriginWeave sessions." };
export default function AccountPage() {
  return <SiteLayout><AuthGate roles={["admin", "operator", "issuer", "member"]}><AccountSettings /></AuthGate></SiteLayout>;
}
