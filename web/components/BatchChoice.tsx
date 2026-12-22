"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";
import { batchOptions, type OptionGroup } from "@/lib/batch-options";
import { useSiteLocale } from "./SiteLanguage";

type Props = {
  name: string;
  label: string;
  group: OptionGroup;
  defaultValue?: string;
  required?: boolean;
  maxLength?: number;
  onCommit: () => void;
};

export function BatchChoice({ name, label, group, defaultValue = "", required, maxLength, onCommit }: Props) {
  const locale = useSiteLocale();
  const zh = locale === "zh";
  const id = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const searchInput = useRef<HTMLInputElement>(null);
  const [value, setValue] = useState(defaultValue);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const options = useMemo(() => batchOptions(group, locale), [group, locale]);
  const term = query.trim();
  const choices = options.filter(option => option.search.includes(term.toLowerCase()));
  const selected = options.find(option => option.value === value);
  if (term && group !== "country" && !choices.some(option => option.value === term || option.label === term)) {
    choices.push({ value: term, label: (zh ? "使用自定义值：" : "Use custom value: ") + term, search: "" });
  }
  if (!term && value) choices.push({ value: "", label: zh ? "清空选择" : "Clear selection", search: "" });
  const placeholder = group === "country"
    ? (zh ? "搜索国家名称或两位代码" : "Search country name or code")
    : (zh ? "搜索或输入自定义值" : "Search or enter a custom value");
  useEffect(() => {
    if (open) searchInput.current?.focus();
  }, [open]);

  function close() {
    setOpen(false);
    trigger.current?.focus();
  }
  function select(next: string) {
    if (next !== value) {
      setValue(next);
      onCommit();
    }
    close();
  }
  return <div className="relative grid min-w-0 gap-1.5 self-start text-sm font-medium"
    onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false); }}>
    <span id={id + "-label"}>{label}{required && <span aria-hidden="true"> *</span>}</span>
    <input type="hidden" name={name} value={value} />
    <button type="button" ref={trigger} aria-labelledby={id + "-label " + id + "-value"}
      aria-expanded={open} aria-haspopup="listbox" aria-controls={open ? id : undefined}
      className="flex min-h-10 min-w-0 items-center justify-between gap-2 rounded-md border border-input bg-background px-3 py-2 text-start"
      onClick={() => { setQuery(""); setActive(0); setOpen(!open); }}>
      <span id={id + "-value"} className="truncate">{selected?.label || value || (zh ? "请选择" : "Select…")}</span>
      <ChevronDown size={16} aria-hidden className="shrink-0" />
    </button>
    {open && <div className="absolute inset-x-0 top-full z-30 mt-1 min-w-0 rounded-md border border-input bg-background p-1">
      <input ref={searchInput} role="combobox" aria-expanded="true" aria-autocomplete="list"
        aria-labelledby={id + "-label"} aria-controls={id} aria-activedescendant={choices[active] ? id + "-" + active : undefined}
        className="min-h-10 w-full rounded border px-2 text-sm" placeholder={placeholder} value={query}
        maxLength={group === "country" ? undefined : maxLength}
        onChange={event => { event.stopPropagation(); setQuery(event.target.value); setActive(0); }}
        onKeyDown={event => {
          if (event.nativeEvent.isComposing || event.keyCode === 229) return;
          if (event.key === "Escape") { event.preventDefault(); close(); }
          if (event.key === "Enter") { event.preventDefault(); if (choices[active]) select(choices[active].value); }
          if ((event.key === "ArrowDown" || event.key === "ArrowUp") && choices.length) {
            event.preventDefault();
            const index = Math.max(0, Math.min(choices.length - 1, active + (event.key === "ArrowDown" ? 1 : -1)));
            setActive(index);
            document.getElementById(id + "-" + index)?.scrollIntoView({ block: "nearest" });
          }
        }} />
      <ul id={id} role="listbox" aria-labelledby={id + "-label"} className="mt-1 max-h-52 overflow-y-auto overscroll-contain">
        {choices.map((choice, i) => <li key={choice.value} id={id + "-" + i} role="option" aria-selected={choice.value === value}
          className={"flex min-h-10 cursor-pointer items-center justify-between gap-2 px-2 py-1 hover:bg-muted " + (i === active ? "bg-muted" : "")}
          onMouseDown={event => event.preventDefault()} onClick={() => select(choice.value)}>
          <span className="break-words">{choice.label}</span>{choice.value === value && <Check size={14} aria-hidden />}
        </li>)}
      </ul>
      {!choices.length && <p role="status" className="p-2 text-muted-foreground">{zh ? "没有匹配项，请更换关键词。" : "No matches. Try another search."}</p>}
    </div>}
  </div>;
}
