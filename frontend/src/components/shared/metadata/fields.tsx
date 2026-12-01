import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { useGroup, useGroups } from "@/hooks/use-groups";
import { cn, formatDate, formatRelativeTime } from "@/lib/utils";
import { KNOWN_COMMANDS, type FieldKind } from "./schema";
import { parseTimestamp, toDateTimeInput, type Metadata } from "./utils";

export interface GroupOption {
  group_id: string;
  name: string | null;
}

export interface FieldProps {
  value: unknown;
  onChange: (value: unknown) => void;
  /** Groups worth suggesting first, e.g. the bakchod's own groups. */
  suggestedGroups?: GroupOption[];
}

const textareaClass =
  "w-full border border-input bg-background/65 p-3 text-sm focus-visible:border-primary/65 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/35";

export function FieldControl({ kind, ...props }: FieldProps & { kind: FieldKind }) {
  switch (kind) {
    case "boolean":
      return <BooleanField {...props} />;
    case "text":
      return <TextField {...props} />;
    case "number":
      return <NumberField {...props} />;
    case "datetime":
      return <DateTimeField {...props} />;
    case "groupIds":
      return <GroupIdsField {...props} />;
    case "routes":
      return <RoutesField {...props} />;
    case "commands":
      return <CommandsField {...props} />;
    case "memory":
      return <MemoryField {...props} />;
    case "summary":
      return <SummaryField {...props} />;
    case "recentQuotes":
      return <RecentQuotesField {...props} />;
  }
}

/** Kinds whose control is small enough to sit beside the label. */
export const INLINE_KINDS = new Set<FieldKind>(["boolean", "text", "number", "datetime"]);

function BooleanField({ value, onChange }: FieldProps) {
  return (
    <Switch checked={value === true} onCheckedChange={(checked) => onChange(checked)} />
  );
}

function TextField({ value, onChange }: FieldProps) {
  return (
    <Input
      className="h-9 w-full sm:w-56"
      value={typeof value === "string" ? value : ""}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

function NumberField({ value, onChange }: FieldProps) {
  return (
    <Input
      className="h-9 w-full sm:w-32"
      type="number"
      placeholder="empty"
      value={typeof value === "number" ? value : ""}
      onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))}
    />
  );
}

function DateTimeField({ value, onChange }: FieldProps) {
  const date = parseTimestamp(value);
  return (
    <div className="flex flex-col items-stretch gap-1 sm:items-end">
      <Input
        className="h-9 w-full font-mono text-xs sm:w-60"
        type="datetime-local"
        step={1}
        value={toDateTimeInput(value)}
        onChange={(e) => onChange(e.target.value || null)}
      />
      <span className="text-xs text-muted-foreground">
        {date ? formatRelativeTime(date) : "never"}
      </span>
    </div>
  );
}

// --- Groups -----------------------------------------------------------------

function GroupName({ groupId }: { groupId: string }) {
  const { data, isError } = useGroup(groupId);
  if (isError) return <span className="text-destructive">unknown chat</span>;
  return <span>{data?.name ?? "…"}</span>;
}

function GroupChip({ groupId, onRemove }: { groupId: string; onRemove: () => void }) {
  return (
    <span className="inline-flex items-center gap-2 border border-border bg-secondary/70 py-1 pl-3 pr-1 text-sm">
      <Link
        to={`/groups/${groupId}`}
        className="hover:text-primary hover:underline"
        title={groupId}
      >
        <GroupName groupId={groupId} />
      </Link>
      <span className="font-mono text-[10px] text-muted-foreground">{groupId}</span>
      <button
        type="button"
        onClick={onRemove}
        aria-label={`Remove ${groupId}`}
        className="flex h-6 w-6 items-center justify-center text-muted-foreground hover:bg-destructive/20 hover:text-destructive"
      >
        <X className="h-3.5 w-3.5" />
      </button>
    </span>
  );
}

function GroupPicker({
  exclude,
  onPick,
  suggestedGroups,
}: {
  exclude: string[];
  onPick: (groupId: string) => void;
  suggestedGroups?: GroupOption[];
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const search = useDebouncedValue(query.trim(), 250);
  const { data } = useGroups(1, search, "group");

  const pick = (groupId: string) => {
    onPick(groupId);
    setQuery("");
    setOpen(false);
  };

  if (!open) {
    return (
      <Button variant="outline" size="sm" onClick={() => setOpen(true)}>
        <Plus className="mr-1 h-3.5 w-3.5" /> Add group
      </Button>
    );
  }

  const suggestions = (search ? [] : suggestedGroups ?? []).filter(
    (g) => g.group_id.startsWith("-") && !exclude.includes(g.group_id)
  );
  const results = (data?.groups ?? [])
    .filter((g) => !exclude.includes(g.group_id))
    .filter((g) => !suggestions.some((s) => s.group_id === g.group_id))
    .slice(0, 8);
  const options = [...suggestions, ...results];

  return (
    <div className="w-full space-y-1 border border-primary/50 bg-background p-2">
      <div className="flex gap-2">
        <Input
          autoFocus
          className="h-9"
          placeholder="Search groups or paste an ID"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Escape") setOpen(false);
            if (e.key === "Enter" && /^-\d+$/.test(query.trim())) pick(query.trim());
          }}
        />
        <Button variant="ghost" size="sm" onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
      <ul className="max-h-60 overflow-auto scrollbar-theme">
        {options.map((g, i) => (
          <li key={g.group_id}>
            <button
              type="button"
              onClick={() => pick(g.group_id)}
              className="flex w-full items-center justify-between gap-3 px-2 py-1.5 text-left text-sm hover:bg-primary/15"
            >
              <span>
                {g.name ?? "Untitled"}
                {i < suggestions.length && (
                  <span className="ml-2 text-[10px] uppercase tracking-wider text-primary">
                    member
                  </span>
                )}
              </span>
              <span className="font-mono text-[10px] text-muted-foreground">{g.group_id}</span>
            </button>
          </li>
        ))}
        {options.length === 0 && (
          <li className="px-2 py-1.5 text-sm text-muted-foreground">
            {/^-\d+$/.test(query.trim()) ? "Press Enter to add this ID" : "No groups found"}
          </li>
        )}
      </ul>
    </div>
  );
}

/** `{ group_ids: number[] }` - the bot compares these against chat.id, an int. */
function GroupIdsField({ value, onChange, suggestedGroups }: FieldProps) {
  const current = (value && typeof value === "object" ? value : {}) as Metadata;
  const ids = Array.isArray(current.group_ids) ? (current.group_ids as unknown[]) : [];
  const idStrings = ids.map(String);

  const setIds = (next: unknown[]) => onChange({ ...current, group_ids: next });

  return (
    <div className="flex flex-wrap items-center gap-2">
      {ids.length === 0 && <span className="text-sm text-muted-foreground">No groups.</span>}
      {ids.map((id, index) => (
        <GroupChip
          key={String(id)}
          groupId={String(id)}
          onRemove={() => setIds(ids.filter((_, i) => i !== index))}
        />
      ))}
      <GroupPicker
        exclude={idStrings}
        suggestedGroups={suggestedGroups}
        onPick={(groupId) => setIds([...ids, Number(groupId)])}
      />
    </div>
  );
}

/** `[{ to_group: "-100…" }]` */
function RoutesField({ value, onChange, suggestedGroups }: FieldProps) {
  const routes = (Array.isArray(value) ? value : []) as Metadata[];
  const targets = routes.map((r) => String(r.to_group));

  return (
    <div className="flex flex-wrap items-center gap-2">
      {routes.length === 0 && <span className="text-sm text-muted-foreground">Not forwarding.</span>}
      {routes.map((route, index) => (
        <GroupChip
          key={`${route.to_group}-${index}`}
          groupId={String(route.to_group)}
          onRemove={() => onChange(routes.filter((_, i) => i !== index))}
        />
      ))}
      <GroupPicker
        exclude={targets}
        suggestedGroups={suggestedGroups}
        onPick={(groupId) => onChange([...routes, { to_group: groupId }])}
      />
    </div>
  );
}

// --- Group features -----------------------------------------------------------

function CommandsField({ value, onChange }: FieldProps) {
  const commands = (Array.isArray(value) ? value : []).filter(
    (c): c is string => typeof c === "string"
  );
  const others = commands.filter((c) => !KNOWN_COMMANDS.some((k) => k.name === c));

  const toggle = (name: string, on: boolean) =>
    onChange(on ? [...commands.filter((c) => c !== name), name] : commands.filter((c) => c !== name));

  return (
    <div className="flex flex-wrap gap-x-6 gap-y-3">
      {KNOWN_COMMANDS.map((command) => (
        <label key={command.name} className="flex items-center gap-3 font-mono text-sm">
          <Switch
            checked={commands.includes(command.name)}
            onCheckedChange={(checked) => toggle(command.name, checked)}
          />
          {command.label}
        </label>
      ))}
      {others.map((name) => (
        <span
          key={name}
          className="inline-flex items-center gap-2 border border-border px-2 font-mono text-sm"
        >
          {name}
          <button type="button" onClick={() => toggle(name, false)} aria-label={`Remove ${name}`}>
            <X className="h-3.5 w-3.5 text-muted-foreground hover:text-destructive" />
          </button>
        </span>
      ))}
    </div>
  );
}

interface MemoryNote {
  id?: number;
  text?: string;
  about?: string | null;
  added_by?: string;
  added_at?: string;
}

function MemoryField({ value, onChange }: FieldProps) {
  const notes = (Array.isArray(value) ? value : []) as MemoryNote[];
  const [text, setText] = useState("");
  const [about, setAbout] = useState("");

  const update = (index: number, changes: Partial<MemoryNote>) =>
    onChange(notes.map((n, i) => (i === index ? { ...n, ...changes } : n)));

  const add = () => {
    if (!text.trim()) return;
    const nextId = Math.max(0, ...notes.map((n) => Number(n.id) || 0)) + 1;
    onChange([
      ...notes,
      {
        id: nextId,
        text: text.trim(),
        about: about.trim() || null,
        added_by: "web ui",
        added_at: new Date().toISOString().slice(0, 19),
      },
    ]);
    setText("");
    setAbout("");
  };

  return (
    <div className="space-y-2">
      {notes.length === 0 && <p className="text-sm text-muted-foreground">No notes yet.</p>}
      {notes.map((note, index) => (
        <div key={note.id ?? index} className="flex gap-3 border border-border/70 bg-background/40 p-3">
          <span className="pt-2 font-mono text-xs text-primary">#{note.id}</span>
          <div className="min-w-0 flex-1 space-y-2">
            <textarea
              className={cn(textareaClass, "min-h-[2.5rem]")}
              rows={2}
              value={note.text ?? ""}
              onChange={(e) => update(index, { text: e.target.value })}
            />
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
              <label className="flex items-center gap-2">
                about
                <Input
                  className="h-7 w-40 text-xs"
                  value={note.about ?? ""}
                  placeholder="—"
                  onChange={(e) => update(index, { about: e.target.value || null })}
                />
              </label>
              {note.added_by && <span>by {note.added_by}</span>}
              {note.added_at && <span>{formatDate(note.added_at)}</span>}
            </div>
          </div>
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8 shrink-0 hover:text-destructive"
            aria-label={`Delete note ${note.id}`}
            onClick={() => onChange(notes.filter((_, i) => i !== index))}
          >
            <Trash2 className="h-4 w-4" />
          </Button>
        </div>
      ))}
      <div className="flex flex-col gap-2 border border-dashed border-border p-3 sm:flex-row">
        <Input
          className="h-9 flex-1"
          placeholder="New note"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && add()}
        />
        <Input
          className="h-9 sm:w-40"
          placeholder="About (optional)"
          value={about}
          onChange={(e) => setAbout(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && add()}
        />
        <Button size="sm" variant="outline" onClick={add} disabled={!text.trim()}>
          <Plus className="mr-1 h-3.5 w-3.5" /> Add
        </Button>
      </div>
    </div>
  );
}

function SummaryField({ value }: FieldProps) {
  const summary = (value && typeof value === "object" ? value : null) as Metadata | null;
  if (!summary) {
    return <p className="text-sm text-muted-foreground">No summary yet.</p>;
  }
  return (
    <div className="space-y-2">
      <p className="max-h-48 overflow-auto whitespace-pre-wrap border-l-2 border-primary/60 bg-background/40 p-3 text-sm scrollbar-theme">
        {String(summary.text ?? "")}
      </p>
      <p className="text-xs text-muted-foreground">
        Covers messages until {summary.until ? formatDate(String(summary.until)) : "?"}
        {summary.updated_at ? ` · updated ${formatRelativeTime(String(summary.updated_at))}` : ""}
      </p>
    </div>
  );
}

function RecentQuotesField({ value, onChange }: FieldProps) {
  const quotes = (value && typeof value === "object" ? value : {}) as Record<string, number>;
  const entries = Object.entries(quotes).sort((a, b) => b[1] - a[1]);

  if (entries.length === 0) {
    return <p className="text-sm text-muted-foreground">None.</p>;
  }

  return (
    <ul className="divide-y divide-border/50 border border-border/70">
      {entries.map(([quoteId, postedAt]) => (
        <li key={quoteId} className="flex items-center justify-between gap-3 px-3 py-1.5 text-sm">
          <span className="truncate font-mono text-xs">{quoteId}</span>
          <span className="flex items-center gap-3 text-xs text-muted-foreground">
            {formatRelativeTime(new Date(postedAt * 1000))}
            <button
              type="button"
              aria-label={`Forget ${quoteId}`}
              onClick={() => {
                const next = { ...quotes };
                delete next[quoteId];
                onChange(next);
              }}
              className="hover:text-destructive"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </span>
        </li>
      ))}
    </ul>
  );
}

// --- Anything else --------------------------------------------------------------

/** Raw JSON editor for one value; only reports valid JSON upward. */
export function JsonValueField({ value, onChange }: FieldProps) {
  const [text, setText] = useState(() => JSON.stringify(value, null, 2));
  const [error, setError] = useState<string | null>(null);

  return (
    <div className="space-y-1">
      <textarea
        className={cn(textareaClass, "font-mono text-xs", error && "border-destructive")}
        rows={Math.min(10, Math.max(2, text.split("\n").length))}
        value={text}
        spellCheck={false}
        onChange={(e) => {
          setText(e.target.value);
          try {
            onChange(JSON.parse(e.target.value));
            setError(null);
          } catch {
            setError("Invalid JSON - not applied");
          }
        }}
      />
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}
