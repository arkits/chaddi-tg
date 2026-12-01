import { useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/shared/page-header";
import { DataTable } from "@/components/shared/data-table";
import { LoadingState } from "@/components/shared/loading-state";
import { Pagination } from "@/components/shared/pagination";
import { SearchInput } from "@/components/shared/search-input";
import { Badge } from "@/components/ui/badge";
import { useGroups, type ChatType, type Group } from "@/hooks/use-groups";
import { useListSearch } from "@/hooks/use-list-search";
import { cn, formatRelativeTime } from "@/lib/utils";

type ChatFilter = ChatType | "all";

const FILTERS: { value: ChatFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "group", label: "Groups" },
  { value: "private", label: "DMs" },
];

export default function Groups() {
  const navigate = useNavigate();
  const { input, setInput, search, page, setPage, filter, setFilter } =
    useListSearch<ChatFilter>("all");
  const { data, isLoading, isFetching } = useGroups(page, search, filter);

  const columns = [
    {
      key: "name",
      header: "Name",
      render: (g: Group) => (
        <span className="flex items-center gap-2">
          {g.name ?? <span className="text-muted-foreground">Untitled</span>}
          {g.chat_type === "private" && <Badge variant="secondary">DM</Badge>}
        </span>
      ),
    },
    {
      key: "group_id",
      header: "ID",
      render: (g: Group) => (
        <span className="font-mono text-xs text-muted-foreground">
          {g.group_id}
        </span>
      ),
    },
    {
      key: "updated",
      header: "Last Active",
      render: (g: Group) => formatRelativeTime(g.updated),
    },
  ];

  const total = data?.total_groups ?? 0;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Groups"
        description={
          search ? `${total} matching “${search}”` : `${total} total chats`
        }
      />

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <SearchInput
          value={input}
          onChange={setInput}
          placeholder="Search by name, ID or DM username"
          isSearching={isFetching && !isLoading}
          className="sm:max-w-md"
        />
        <div
          role="radiogroup"
          aria-label="Chat type"
          className="flex border border-input"
        >
          {FILTERS.map((f) => (
            <button
              key={f.value}
              role="radio"
              aria-checked={filter === f.value}
              onClick={() => setFilter(f.value)}
              className={cn(
                "h-11 px-4 text-xs font-semibold uppercase tracking-wider transition-colors",
                filter === f.value
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:bg-muted hover:text-foreground"
              )}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      {isLoading ? (
        <LoadingState />
      ) : data && data.groups.length > 0 ? (
        <DataTable
          columns={columns}
          data={data.groups}
          keyExtractor={(g) => g.group_id}
          onRowClick={(g) =>
            navigate(`/groups/${g.group_id}`, { viewTransition: true })
          }
        />
      ) : (
        <p className="py-8 text-center text-muted-foreground">
          No chats match{search ? ` “${search}”` : ""}.
        </p>
      )}

      {data && (
        <Pagination
          page={data.current_page}
          totalPages={data.total_pages}
          onPageChange={setPage}
        />
      )}
    </div>
  );
}
