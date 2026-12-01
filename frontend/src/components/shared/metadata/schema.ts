/**
 * Every metadata key the bot reads or writes, so the editor can show a real
 * control instead of raw JSON. Keep in sync with the handlers listed per key.
 */

export type FieldKind =
  | "boolean"
  | "text"
  | "number"
  | "datetime"
  | "groupIds"
  | "routes"
  | "commands"
  | "memory"
  | "summary"
  | "recentQuotes";

export interface FieldDef {
  key: string;
  label: string;
  description: string;
  kind: FieldKind;
  section: string;
  /** Value used when the key is first added from the editor. */
  empty: () => unknown;
  /** Where in the bot this is read or written. */
  source: string;
}

export interface SectionDef {
  id: string;
  title: string;
  description: string;
}

export interface MetadataSchema {
  sections: SectionDef[];
  fields: FieldDef[];
}

/**
 * Keys copied into bakchod/group metadata by an old bug (a dict shared between
 * every new row's default metadata picked up /ai CommandUsage data). Nothing
 * reads them here.
 */
export const STRAY_KEYS: Record<string, string> = {
  user_message: "/ai request text",
  bot_response: "/ai response text",
  message_id: "/ai request message id",
  response_message_id: "/ai response message id",
  response_message_ids: "/ai response message ids",
};

export const STRAY_KEY_REASON =
  "Copied here from /ai command history by a shared-default bug. Nothing reads it from here, so it's safe to remove.";

export const BAKCHOD_SCHEMA: MetadataSchema = {
  sections: [
    {
      id: "access",
      title: "Access",
      description: "Commands this user is allowed to run.",
    },
    {
      id: "effects",
      title: "Roll effects",
      description:
        "Punishments from /roll. They apply in the listed groups until a new roll lifts them.",
    },
    {
      id: "routing",
      title: "Message routing",
      description: "Forward everything this user posts to other groups.",
    },
    {
      id: "state",
      title: "Cooldowns & state",
      description: "Written by the bot as they play. Clear a cooldown to let them go again.",
    },
  ],
  fields: [
    {
      key: "dalle",
      label: "DALL·E access",
      description: "Allows /dalle image generation.",
      kind: "boolean",
      section: "access",
      empty: () => true,
      source: "handlers/dalle.py",
    },
    {
      key: "censored",
      label: "Censored",
      description: "The bot deletes every message they send in these groups.",
      kind: "groupIds",
      section: "effects",
      empty: () => ({ group_ids: [] }),
      source: "handlers/defaults.py, roll.py (mute_user)",
    },
    {
      key: "auto_mom",
      label: "Auto-mom",
      description: "Half their messages in these groups get a /mom reply.",
      kind: "groupIds",
      section: "effects",
      empty: () => ({ group_ids: [] }),
      source: "handlers/defaults.py, roll.py (auto_mom)",
    },
    {
      key: "route-messages",
      label: "Forward messages to",
      description: "Each message they send anywhere is forwarded to these chats.",
      kind: "routes",
      section: "routing",
      empty: () => [],
      source: "handlers/defaults.py",
    },
    {
      key: "last_time_gambled",
      label: "Last gambled",
      description: "/gamble has a cooldown from this time.",
      kind: "datetime",
      section: "state",
      empty: () => null,
      source: "handlers/gamble.py",
    },
    {
      key: "last_time_rolled",
      label: "Last rolled",
      description: "/roll has a cooldown from this time.",
      kind: "datetime",
      section: "state",
      empty: () => null,
      source: "handlers/roll.py",
    },
    {
      key: "sutta_ittr",
      label: "Sutta progress",
      description: "Step of the /sutta animation in progress. Empty when idle.",
      kind: "number",
      section: "state",
      empty: () => null,
      source: "handlers/sutta.py",
    },
    {
      key: "last_weather_location",
      label: "Weather location",
      description: "Used by /weather when no location is given.",
      kind: "text",
      section: "state",
      empty: () => "",
      source: "handlers/weather.py",
    },
  ],
};

export const KNOWN_COMMANDS: { name: string; label: string }[] = [
  { name: "ask", label: "/ask" },
  { name: "ai", label: "/ai" },
];

export const GROUP_SCHEMA: MetadataSchema = {
  sections: [
    {
      id: "features",
      title: "Features",
      description: "Opt-in commands and scheduled posts for this chat.",
    },
    {
      id: "ai",
      title: "AI memory",
      description: "What /ai remembers about this chat.",
    },
    {
      id: "gm",
      title: "Good morning",
      description: "State for the daily good-morning post.",
    },
  ],
  fields: [
    {
      key: "enabled_commands",
      label: "Enabled commands",
      description: "Commands that only work in chats that opted in (/set ask on).",
      kind: "commands",
      section: "features",
      empty: () => [],
      source: "handlers/setter.py, ask.py, ai.py",
    },
    {
      key: "good_morning_enabled",
      label: "Good morning post",
      description:
        "Daily greeting with a quote from this chat. Turned off automatically if the bot can't post.",
      kind: "boolean",
      section: "features",
      empty: () => true,
      source: "domain/scheduler.py",
    },
    {
      key: "ai_memory",
      label: "Notes",
      description: "Facts /ai saved with its remember tool. It sees these in every reply.",
      kind: "memory",
      section: "ai",
      empty: () => [],
      source: "handlers/ai_history.py",
    },
    {
      key: "ai_summary",
      label: "Conversation summary",
      description:
        "Rolling summary of older messages. Clear it to have the bot rebuild it.",
      kind: "summary",
      section: "ai",
      empty: () => null,
      source: "handlers/ai_history.py",
    },
    {
      key: "ai_thread_cleared_at",
      label: "History cleared at",
      description: "/ai ignores messages before this time (/set ai clear).",
      kind: "datetime",
      section: "ai",
      empty: () => null,
      source: "handlers/setter.py, ai_history.py",
    },
    {
      key: "recent_quote_ids",
      label: "Recently posted quotes",
      description: "Quotes skipped for two weeks after being posted. Remove one to allow it again.",
      kind: "recentQuotes",
      section: "gm",
      empty: () => ({}),
      source: "domain/scheduler.py",
    },
  ],
};
