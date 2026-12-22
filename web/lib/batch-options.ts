import type { SiteLocale } from "./site-copy";

export type BatchOption = { value: string; label: string; search: string };
export type OptionGroup = "material" | "country" | "process" | "certification";

// Stored values follow the existing textile schema and seed passports.
// The labels are suggestions for authoring, not claims about a particular batch.
const materials = [
  ["Cotton", "棉"], ["Organic Cotton", "有机棉"], ["Recycled Cotton", "再生棉"],
  ["Elastane", "氨纶"], ["Polyester", "聚酯纤维"], ["Recycled Polyester", "再生聚酯纤维"],
  ["Responsible Wool", "负责任羊毛"], ["European Linen", "欧洲亚麻"],
] as const;
const processes = [
  ["fiber-production", "纤维生产"], ["fiber-recycling", "纤维回收"],
  ["wool-production", "羊毛生产"], ["linen-production", "亚麻生产"], ["spinning", "纺纱"],
  ["weaving", "梭织"], ["knitting", "针织"], ["dyeing", "染色"],
  ["finishing", "后整理"], ["cut-make-trim", "裁剪缝制"],
] as const;
const certifications = ["GOTS", "GRS", "OEKO-TEX Standard 100", "RWS"];

// ISO 3166-1 alpha-2 codes, extracted from pycountry 26.2.16 (iso-codes).
const countryCodes = "AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW".split(" ");

function countries(locale: SiteLocale): BatchOption[] {
  const local = new Intl.DisplayNames([locale], { type: "region" });
  const english = new Intl.DisplayNames(["en"], { type: "region" });
  return countryCodes.map(value => ({
    value, label: local.of(value) + " · " + value,
    search: [value, local.of(value), english.of(value)].join(" ").toLowerCase(),
  })).sort((a, b) => a.label.localeCompare(b.label, locale));
}

function labels(rows: readonly (readonly [string, string])[], locale: SiteLocale): BatchOption[] {
  return rows.map(([value, chinese]) => ({
    value, label: locale === "zh" ? chinese : value,
    search: (value + " " + chinese).toLowerCase(),
  }));
}

export function batchOptions(group: OptionGroup, locale: SiteLocale): BatchOption[] {
  if (group === "country") return countries(locale);
  if (group === "certification") return certifications.map(value => ({ value, label: value, search: value.toLowerCase() }));
  return labels(group === "material" ? materials : processes, locale);
}
