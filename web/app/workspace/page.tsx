import { SiteLayout } from "@/components/SiteLayout";
import { AuthGate } from "@/components/AuthGate";
import { Workspace } from "@/components/Workspace";

export const metadata = { title: "My workspace", description: "Manage your products, draft passports and published versions." };
export default function WorkspacePage() {
  return <SiteLayout current="/workspace"><AuthGate roles={["admin", "operator", "member"]} intent="create"><Workspace /></AuthGate></SiteLayout>;
}
