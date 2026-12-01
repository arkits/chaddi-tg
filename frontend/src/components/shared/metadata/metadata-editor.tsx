import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Plus, RotateCcw, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type { MetadataPatch } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import {
  FieldControl,
  INLINE_KINDS,
  JsonValueField,
  type GroupOption,
} from "./fields";
import { STRAY_KEY_REASON, STRAY_KEYS, type FieldDef, type MetadataSchema } from "./schema";
import { changedKeys, computePatch, describeValue, stableStringify, type Metadata } from "./utils";

interface MetadataEditorProps {
  metadata: Metadata | undefined;
  schema: MetadataSchema;
  onSave: (patch: MetadataPatch) => Promise<unknown>;
  isPending?: boolean;
  suggestedGroups?: GroupOption[];
}

type Mode = "visual" | "json";

export function MetadataEditor({
  metadata,
  schema,
  onSave,
  isPending,
  suggestedGroups,
}: MetadataEditorProps) {
  const serverValue = useMemo(() => metadata ?? {}, [metadata]);
  // What the draft started from - the patch is computed against this, not the
  // latest server value, so bot writes made meanwhile aren't reverted.
  const [baseline, setBaseline] = useState<Metadata>(serverValue);
  const [draft, setDraft] = useState<Metadata>(serverValue);
  const [mode, setMode] = useState<Mode>("visual");
  const [jsonText, setJsonText] = useState("");
  const [jsonError, setJsonError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  const changed = useMemo(() => changedKeys(baseline, draft), [baseline, draft]);
  const isDirty = changed.size > 0;

  // Follow the server while there's nothing unsaved
  useEffect(() => {
    if (!isDirty) {
      setBaseline(serverValue);
      setDraft(serverValue);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [serverValue]);

  const setKey = (key: string, value: unknown) => setDraft((d) => ({ ...d, [key]: value }));
  const unsetKey = (key: string) =>
    setDraft((d) => {
      const next = { ...d };
      delete next[key];
      return next;
    });
  const revertKey = (key: string) =>
    key in baseline ? setKey(key, baseline[key]) : unsetKey(key);

  const switchMode = (next: Mode) => {
    if (next === mode) return;
    if (next === "json") {
      setJsonText(JSON.stringify(draft, null, 2));
      setJsonError(null);
    } else if (jsonError) {
      return; // keep them in JSON mode until it parses
    }
    setMode(next);
  };

  const onJsonChange = (text: string) => {
    setJsonText(text);
    try {
      const parsed = JSON.parse(text);
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("Metadata must be a JSON object");
      }
      setDraft(parsed);
      setJsonError(null);
    } catch (e) {
      setJsonError(e instanceof Error ? e.message : "Invalid JSON");
    }
  };

  const discard = () => {
    setBaseline(serverValue);
    setDraft(serverValue);
    setJsonText(JSON.stringify(serverValue, null, 2));
    setJsonError(null);
    setSaveError(null);
  };

  const save = async () => {
    setSaveError(null);
    try {
      const result = (await onSave(computePatch(baseline, draft))) as
        | { metadata?: Metadata }
        | undefined;
      const saved = result?.metadata ?? draft;
      setBaseline(saved);
      setDraft(saved);
      setJsonText(JSON.stringify(saved, null, 2));
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : "Save failed");
    }
  };

  const knownKeys = new Set(schema.fields.map((f) => f.key));
  const strayKeys = Object.keys(draft).filter((k) => k in STRAY_KEYS);
  const otherKeys = Object.keys(draft).filter((k) => !knownKeys.has(k) && !(k in STRAY_KEYS));
  const removedKeys = [...changed].filter((k) => !(k in draft) && !knownKeys.has(k));

  return (
    <Card className="hover:translate-y-0">
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <CardTitle>Metadata</CardTitle>
          {strayKeys.length > 0 && (
            <Badge variant="destructive" title={STRAY_KEY_REASON}>
              {strayKeys.length} stray
            </Badge>
          )}
        </div>
        <div role="tablist" aria-label="Editor mode" className="flex border border-input">
          {(["visual", "json"] as const).map((m) => (
            <button
              key={m}
              role="tab"
              aria-selected={mode === m}
              onClick={() => switchMode(m)}
              disabled={m === "visual" && !!jsonError}
              className={cn(
                "h-9 px-4 text-xs font-semibold uppercase tracking-wider transition-colors disabled:opacity-40",
                mode === m
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:bg-muted hover:text-foreground"
              )}
            >
              {m === "visual" ? "Visual" : "JSON"}
            </button>
          ))}
        </div>
      </CardHeader>

      <CardContent className="space-y-8">
        {mode === "json" ? (
          <div className="space-y-2">
            <textarea
              className={cn(
                "min-h-[24rem] w-full border border-input bg-muted p-4 font-mono text-sm focus-visible:border-primary/65 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/35",
                jsonError && "border-destructive"
              )}
              value={jsonText}
              onChange={(e) => onJsonChange(e.target.value)}
              spellCheck={false}
            />
            {jsonError && <p className="text-sm text-destructive">{jsonError}</p>}
          </div>
        ) : (
          <>
            {schema.sections.map((section) => (
              <section key={section.id} className="space-y-1">
                <SectionHeading title={section.title} description={section.description} />
                <div className="divide-y divide-border/40">
                  {schema.fields
                    .filter((f) => f.section === section.id)
                    .map((field) => (
                      <KnownFieldRow
                        key={field.key}
                        field={field}
                        draft={draft}
                        changed={changed.has(field.key)}
                        onChange={(v) => setKey(field.key, v)}
                        onAdd={() => setKey(field.key, field.empty())}
                        onUnset={() => unsetKey(field.key)}
                        onRevert={() => revertKey(field.key)}
                        suggestedGroups={suggestedGroups}
                      />
                    ))}
                </div>
              </section>
            ))}

            {strayKeys.length > 0 && (
              <section className="space-y-3 border border-destructive/40 bg-destructive/5 p-4">
                <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                  <div className="flex gap-3">
                    <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-destructive" />
                    <div>
                      <h3 className="text-lg">Stray keys</h3>
                      <p className="text-sm text-muted-foreground">{STRAY_KEY_REASON}</p>
                    </div>
                  </div>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => strayKeys.forEach(unsetKey)}
                  >
                    <Trash2 className="mr-1 h-3.5 w-3.5" /> Remove all
                  </Button>
                </div>
                <ul className="space-y-1">
                  {strayKeys.map((key) => (
                    <li
                      key={key}
                      className="flex items-center justify-between gap-3 text-sm"
                    >
                      <span className="min-w-0 truncate">
                        <code className="text-destructive">{key}</code>
                        <span className="ml-3 text-muted-foreground">
                          {describeValue(draft[key])}
                        </span>
                      </span>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => unsetKey(key)}
                        aria-label={`Remove ${key}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            <section className="space-y-1">
              <SectionHeading
                title="Other keys"
                description="Keys the editor doesn't know about. Edited as raw JSON."
              />
              <div className="divide-y divide-border/40">
                {otherKeys.map((key) => (
                  <FieldRow
                    key={key}
                    label={<code>{key}</code>}
                    changed={changed.has(key)}
                    onRevert={() => revertKey(key)}
                    onUnset={() => unsetKey(key)}
                    stacked
                  >
                    <JsonValueField
                      // remount on revert/discard so the text resets
                      key={stableStringify(baseline[key])}
                      value={draft[key]}
                      onChange={(v) => setKey(key, v)}
                    />
                  </FieldRow>
                ))}
                {removedKeys.map((key) => (
                  <div key={key} className="flex items-center justify-between py-2 text-sm">
                    <span className="text-muted-foreground line-through">
                      <code>{key}</code>
                    </span>
                    <Button variant="ghost" size="sm" onClick={() => revertKey(key)}>
                      <RotateCcw className="mr-1 h-3.5 w-3.5" /> Restore
                    </Button>
                  </div>
                ))}
              </div>
              <AddKeyForm
                existing={Object.keys(draft)}
                onAdd={(key, value) => setKey(key, value)}
              />
            </section>
          </>
        )}
      </CardContent>

      <div
        className={cn(
          "sticky bottom-0 flex flex-col gap-2 border-t-2 border-border bg-card/95 px-5 py-3 backdrop-blur sm:flex-row sm:items-center sm:justify-between md:px-6",
          !isDirty && !saveError && "hidden"
        )}
      >
        <p className="text-sm">
          {saveError ? (
            <span className="text-destructive">{saveError}</span>
          ) : (
            <>
              <span className="font-semibold text-primary">{changed.size}</span> unsaved change
              {changed.size === 1 ? "" : "s"}:{" "}
              <span className="font-mono text-xs text-muted-foreground">
                {[...changed].join(", ")}
              </span>
            </>
          )}
        </p>
        <div className="flex gap-2">
          <Button variant="ghost" size="sm" onClick={discard} disabled={isPending}>
            Discard
          </Button>
          <Button size="sm" onClick={save} disabled={isPending || !!jsonError || !isDirty}>
            {isPending ? "Saving…" : "Save changes"}
          </Button>
        </div>
      </div>
    </Card>
  );
}

function SectionHeading({ title, description }: { title: string; description: string }) {
  return (
    <div className="border-b-2 border-border pb-2">
      <h3 className="text-lg uppercase tracking-wider">{title}</h3>
      <p className="text-sm text-muted-foreground">{description}</p>
    </div>
  );
}

function FieldRow({
  label,
  description,
  meta,
  changed,
  isSet = true,
  onRevert,
  onUnset,
  onAdd,
  stacked,
  children,
}: {
  label: React.ReactNode;
  description?: string;
  meta?: React.ReactNode;
  changed: boolean;
  isSet?: boolean;
  onRevert: () => void;
  onUnset?: () => void;
  onAdd?: () => void;
  stacked?: boolean;
  children?: React.ReactNode;
}) {
  return (
    <div
      className={cn(
        "relative py-4 pl-4",
        changed && "before:absolute before:inset-y-2 before:left-0 before:w-[3px] before:bg-primary"
      )}
    >
      <div
        className={cn(
          "flex flex-col gap-3",
          !stacked && "sm:flex-row sm:items-start sm:justify-between"
        )}
      >
        <div className="min-w-0 space-y-0.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className={cn("font-semibold", !isSet && "text-muted-foreground")}>{label}</span>
            {changed && (
              <span className="text-[10px] font-semibold uppercase tracking-wider text-primary">
                edited
              </span>
            )}
          </div>
          {description && <p className="text-sm text-muted-foreground">{description}</p>}
          {meta}
        </div>
        <div className={cn("flex items-center gap-1", !stacked && "sm:justify-end")}>
          {isSet ? (
            !stacked && children
          ) : (
            <Button variant="outline" size="sm" onClick={onAdd}>
              <Plus className="mr-1 h-3.5 w-3.5" /> Set
            </Button>
          )}
          {changed && (
            <Button variant="ghost" size="icon" className="h-8 w-8" onClick={onRevert} title="Undo">
              <RotateCcw className="h-3.5 w-3.5" />
            </Button>
          )}
          {isSet && onUnset && (
            <Button
              variant="ghost"
              size="icon"
              className="h-8 w-8 hover:text-destructive"
              onClick={onUnset}
              title="Remove key"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </Button>
          )}
        </div>
      </div>
      {isSet && stacked && <div className="mt-3">{children}</div>}
    </div>
  );
}

function KnownFieldRow({
  field,
  draft,
  changed,
  onChange,
  onAdd,
  onUnset,
  onRevert,
  suggestedGroups,
}: {
  field: FieldDef;
  draft: Metadata;
  changed: boolean;
  onChange: (value: unknown) => void;
  onAdd: () => void;
  onUnset: () => void;
  onRevert: () => void;
  suggestedGroups?: GroupOption[];
}) {
  const isSet = field.key in draft;
  return (
    <FieldRow
      label={field.label}
      description={field.description}
      meta={
        <p className="font-mono text-[11px] text-muted-foreground/70" title={field.source}>
          {field.key}
        </p>
      }
      changed={changed}
      isSet={isSet}
      onAdd={onAdd}
      onUnset={onUnset}
      onRevert={onRevert}
      stacked={!INLINE_KINDS.has(field.kind)}
    >
      <FieldControl
        kind={field.kind}
        value={draft[field.key]}
        onChange={onChange}
        suggestedGroups={suggestedGroups}
      />
    </FieldRow>
  );
}

function AddKeyForm({
  existing,
  onAdd,
}: {
  existing: string[];
  onAdd: (key: string, value: unknown) => void;
}) {
  const [key, setKey] = useState("");
  const [value, setValue] = useState("");

  const trimmed = key.trim();
  let parsed: unknown;
  let error: string | null = null;
  if (trimmed && existing.includes(trimmed)) error = "Key already exists";
  else if (value.trim()) {
    try {
      parsed = JSON.parse(value);
    } catch {
      error = "Value must be JSON (strings need quotes)";
    }
  }

  const submit = () => {
    if (!trimmed || error || !value.trim()) return;
    onAdd(trimmed, parsed);
    setKey("");
    setValue("");
  };

  return (
    <div className="space-y-1 pt-3">
      <div className="flex flex-col gap-2 sm:flex-row">
        <Input
          className="h-9 font-mono text-xs sm:w-48"
          placeholder="new_key"
          value={key}
          onChange={(e) => setKey(e.target.value)}
        />
        <Input
          className="h-9 flex-1 font-mono text-xs"
          placeholder='value as JSON, e.g. true, 42, "text", {"a": 1}'
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()}
        />
        <Button
          variant="outline"
          size="sm"
          onClick={submit}
          disabled={!trimmed || !value.trim() || !!error}
        >
          <Plus className="mr-1 h-3.5 w-3.5" /> Add key
        </Button>
      </div>
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}
