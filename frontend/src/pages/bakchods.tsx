import { useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/shared/page-header";
import { DataTable } from "@/components/shared/data-table";
import { LoadingState } from "@/components/shared/loading-state";
import { Pagination } from "@/components/shared/pagination";
import { SearchInput } from "@/components/shared/search-input";
import { useBakchods, type Bakchod } from "@/hooks/use-bakchods";
import { useListSearch } from "@/hooks/use-list-search";
import { formatRelativeTime, formatNumber } from "@/lib/utils";

export default function Bakchods() {
  const navigate = useNavigate();
  const { input, setInput, search, page, setPage } = useListSearch();
  const { data, isLoading, isFetching } = useBakchods(page, search);

  const columns = [
    {
      key: "pretty_name",
      header: "Name",
      render: (b: Bakchod) => b.pretty_name ?? b.username ?? "Unknown",
    },
    {
      key: "username",
      header: "Username",
      render: (b: Bakchod) => (b.username ? `@${b.username}` : "-"),
    },
    {
      key: "tg_id",
      header: "ID",
      render: (b: Bakchod) => (
        <span className="font-mono text-xs text-muted-foreground">{b.tg_id}</span>
      ),
    },
    {
      key: "rokda",
      header: "Rokda",
      render: (b: Bakchod) => formatNumber(Math.floor(b.rokda)),
    },
    {
      key: "lastseen",
      header: "Last Seen",
      render: (b: Bakchod) =>
        b.lastseen ? formatRelativeTime(b.lastseen) : "Never",
    },
  ];

  const total = data?.total_bakchods ?? 0;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Bakchods"
        description={
          search ? `${total} matching “${search}”` : `${total} total users`
        }
      />

      <SearchInput
        value={input}
        onChange={setInput}
        placeholder="Search by name, @username or TG ID"
        isSearching={isFetching && !isLoading}
        className="sm:max-w-md"
      />

      {isLoading ? (
        <LoadingState />
      ) : data && data.bakchods.length > 0 ? (
        <DataTable
          columns={columns}
          data={data.bakchods}
          keyExtractor={(b) => b.tg_id}
          onRowClick={(b) =>
            navigate(`/bakchods/${b.tg_id}`, { viewTransition: true })
          }
        />
      ) : (
        <p className="py-8 text-center text-muted-foreground">
          No bakchods match{search ? ` “${search}”` : ""}.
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
