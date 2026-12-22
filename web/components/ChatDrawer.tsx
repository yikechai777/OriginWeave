"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { PUBLIC_API_BASE_URL, type Lang } from "@/lib/api";
import { t as translate } from "@/lib/i18n";
import { cn } from "@/lib/utils";

type Turn = { role: "user" | "assistant"; content: string };

export function ChatDrawer({ recordId, lang }: { recordId: string; lang?: Lang }) {
  const [open, setOpen] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState("");
  const abortRef = useRef<AbortController | null>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const endRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    setTurns([]); setError(""); setStreaming(false);
    return () => abortRef.current?.abort();
  }, [recordId]);
  useEffect(() => { endRef.current?.scrollIntoView({ block: "nearest" }); }, [turns]);
  useEffect(() => { if (open) inputRef.current?.focus(); }, [open]);

  function closePanel() {
    setOpen(false);
    triggerRef.current?.focus();
  }

  async function send() {
    const question = input.trim();
    if (!question || streaming) return;
    setInput("");
    setError("");
    const next: Turn[] = [...turns.filter(turn => turn.content.trim()), { role: "user", content: question }];
    setTurns(next);
    setStreaming(true);
    setTurns((t) => [...t, { role: "assistant", content: "" }]);

    const ctrl = new AbortController();
    abortRef.current = ctrl;

    try {
      const res = await fetch(
        `${PUBLIC_API_BASE_URL}/api/chat/${encodeURIComponent(recordId)}`,
        {
          method: "POST",
          credentials: "include",
          headers: { "content-type": "application/json", accept: "text/event-stream" },
          body: JSON.stringify({ messages: next.slice(-16) }),
          signal: ctrl.signal,
        },
      );
      if (!res.ok || !res.body) {
        const result = await res.json().catch(() => null);
        throw new Error(typeof result?.detail === "string" ? result.detail : translate(lang, "chat.unavailable", { status: res.status }));
      }
      await consumeSSE(res.body, (event, data) => {
        if (event === "delta") {
          setTurns((t) => {
            const copy = [...t];
            copy[copy.length - 1] = {
              role: "assistant",
              content: copy[copy.length - 1].content + data,
            };
            return copy;
          });
        } else if (event === "error") {
          throw new Error(data);
        }
      });
    } catch (err) {
      if ((err as { name?: string }).name !== "AbortError") {
        setError((err as Error).message);
      }
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  }

  return (
    <>
      <div className="passport-question no-print">
        <Button
          ref={triggerRef}
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          aria-controls="opendpp-chat"
          variant="outline"
          size="sm"
        >
          {translate(lang, "chat.open")}
        </Button>
      </div>

      {open && (
        <aside
          id="opendpp-chat"
          onKeyDown={event => { if (event.key === "Escape") closePanel(); }}
          className={cn(
            "passport-question-panel fixed bottom-4 end-4 z-50 flex w-[min(90vw,28rem)] flex-col rounded-xl border bg-background p-4 shadow-xl no-print",
            "max-h-[70vh]",
          )}
          aria-label={translate(lang, "chat.title")}
        >
          <header className="mb-2 flex items-center justify-between border-b pb-2">
            <strong className="text-sm">{translate(lang, "chat.title")}</strong>
            <button type="button" className="text-sm underline" onClick={closePanel}>{translate(lang, "chat.close")}</button>
            <span className="text-xs text-muted-foreground">
              {translate(lang, "chat.intro")}
            </span>
          </header>

          <div className="mb-3 flex-1 overflow-y-auto rounded-md bg-muted/40 p-3 text-sm">
            {turns.length === 0 && (
              <p className="text-muted-foreground">
                {translate(lang, "chat.empty")}
              </p>
            )}
            <ul className="space-y-3">
              {turns.map((t, i) => (
                <li
                  key={i}
                  className={cn(
                    t.role === "user" ? "text-foreground" : "text-muted-foreground",
                  )}
                >
                  <span className="mr-2 inline-block rounded-full bg-background px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide">
                    {t.role === "user" ? translate(lang, "chat.user") : translate(lang, "chat.assistant")}
                  </span>
                  <span className="whitespace-pre-wrap">{t.content || (streaming && i === turns.length - 1 ? "…" : "")}</span>
                </li>
              ))}
            </ul>
            <div ref={endRef} />
          </div>
          {error && <p role="alert" className="mb-3 rounded-md border border-destructive/20 p-2 text-xs text-destructive">{error}</p>}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void send();
            }}
            className="flex gap-2"
          >
            <input
              ref={inputRef}
              maxLength={4000}
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={translate(lang, "chat.placeholder")}
              aria-label={translate(lang, "chat.placeholder")}
              className="flex-1 rounded-md border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
              disabled={streaming}
            />
            <Button type="submit" disabled={streaming || !input.trim()}>
              {streaming ? "…" : translate(lang, "chat.send")}
            </Button>
          </form>
          {streaming && <button type="button" className="mt-2 text-xs font-semibold text-primary" onClick={() => abortRef.current?.abort()}>{translate(lang, "chat.stop")}</button>}
          <p className="mt-2 text-[11px] leading-relaxed text-muted-foreground">{translate(lang, "chat.note")}</p>
        </aside>
      )}
    </>
  );
}

async function consumeSSE(
  body: ReadableStream<Uint8Array>,
  onEvent: (event: string, data: string) => void,
) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let event = "message";
  let data = "";
  let completed = false;

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let idx;
    while ((idx = buffer.indexOf("\n")) !== -1) {
      const line = buffer.slice(0, idx).replace(/\r$/, "");
      buffer = buffer.slice(idx + 1);

      if (line === "") {
        if (event === "done") completed = true;
        if (data) onEvent(event, data.slice(0, -1));
        event = "message";
        data = "";
        continue;
      }
      if (line.startsWith("event:")) {
        event = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        data += line.slice(5).replace(/^ /, "") + "\n";
      }
    }
  }
  if (!completed) throw new Error("The response was interrupted. Please try again.");
}
