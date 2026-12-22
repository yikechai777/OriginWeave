/** Structural JSON differences. Keys are exact; array entries compare by index. */
export type PassportChange = {
  path: string;
  kind: "added" | "removed" | "modified";
  before?: unknown;
  after?: unknown;
};
export type PassportDiff = { changes: PassportChange[]; truncated: boolean; visited: number };
type Node = { left: unknown; right: unknown; path: string; hasLeft: boolean; hasRight: boolean };
type Children = { parent: Node; keys: (string | number)[] | number; cursor: number };

function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}
function segment(key: string | number) {
  return String(key).replaceAll("~", "~0").replaceAll("/", "~1");
}

export function diffPassportData(before: unknown, after: unknown, options: { maxChanges?: number; maxNodes?: number } = {}): PassportDiff {
  const maxChanges = Math.max(1, Math.floor(options.maxChanges ?? 500));
  const maxNodes = Math.max(1, Math.floor(options.maxNodes ?? 50000));
  const changes: PassportChange[] = [];
  const stack: (Node | Children)[] = [{ left: before, right: after, path: "", hasLeft: true, hasRight: true }];
  let visited = 0;
  // An explicit stack avoids recursion overflow on deeply nested JSON.
  while (stack.length) {
    if (changes.length >= maxChanges || visited >= maxNodes) break;
    const entry = stack.pop()!;
    if ("parent" in entry) {
      const length = typeof entry.keys === "number" ? entry.keys : entry.keys.length;
      if (entry.cursor >= length) continue;
      const key = typeof entry.keys === "number" ? entry.cursor : entry.keys[entry.cursor];
      entry.cursor += 1;
      if (entry.cursor < length) stack.push(entry);
      const left = entry.parent.left as Record<string | number, unknown>;
      const right = entry.parent.right as Record<string | number, unknown>;
      stack.push({ left: left[key], right: right[key], hasLeft: Object.hasOwn(left, key), hasRight: Object.hasOwn(right, key), path: `${entry.parent.path}/${segment(key)}` });
      continue;
    }
    visited += 1;
    if (!entry.hasLeft) changes.push({ path: entry.path, kind: "added", after: entry.right });
    else if (!entry.hasRight) changes.push({ path: entry.path, kind: "removed", before: entry.left });
    else if (entry.left === entry.right) continue;
    else if (Array.isArray(entry.left) && Array.isArray(entry.right)) {
      const length = Math.max(entry.left.length, entry.right.length);
      if (length) stack.push({ parent: entry, keys: length, cursor: 0 });
    } else if (object(entry.left) && object(entry.right)) {
      const keys = [...new Set([...Object.keys(entry.left), ...Object.keys(entry.right)])].sort();
      if (keys.length) stack.push({ parent: entry, keys, cursor: 0 });
    } else changes.push({ path: entry.path, kind: "modified", before: entry.left, after: entry.right });
  }
  return { changes, truncated: stack.length > 0, visited };
}

export function previewPassportValue(value: unknown, maxLength = 1000): string {
  const text = JSON.stringify(value, null, 2) ?? "undefined";
  return text.length > maxLength ? `${text.slice(0, maxLength)}… [preview shortened]` : text;
}
