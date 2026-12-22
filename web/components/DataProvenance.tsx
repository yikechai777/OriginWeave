import { attachmentFileUrl, type Lang, type PassportAttachment } from "@/lib/api";
import { t } from "@/lib/i18n";
import { Info } from "lucide-react";

export function DataProvenance({ attachments, path, lang }: { attachments?: PassportAttachment[]; path?: string; lang?: Lang }) {
  const items = attachments?.filter(item => item.visibility === "public" && item.claim_links.some(link => link.path === path && link.status === "current"));
  return <div className="passport-data-provenance">
    <details className="passport-evidence-note">
      <summary><Info size={14} aria-hidden />{t(lang, "consumer.badgePublisher")}</summary>
      <p>{items?.length || !items ? t(lang, "consumer.sourcesDeclared") : t(lang, "consumer.evidenceNoPublicFile")}</p>
    </details>
    {!!items?.length && <div className="passport-provenance-files">
      <p>{t(lang, "consumer.evidenceTitle")}</p>
      <ul>{items.map(item => <li key={item.id}><a href={attachmentFileUrl(item.id, true)} target="_blank" rel="noopener noreferrer">{item.name}</a></li>)}</ul>
      <p>{t(lang, "consumer.evidenceNote")}</p>
    </div>}
  </div>;
}
