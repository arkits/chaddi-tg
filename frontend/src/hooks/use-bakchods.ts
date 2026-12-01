import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { api, type MetadataPatch } from "@/lib/api-client";
import type { ChatType } from "@/hooks/use-groups";

export interface Bakchod {
  tg_id: string;
  username: string | null;
  pretty_name: string | null;
  rokda: number;
  lastseen: string | null;
  created: string | null;
  updated: string | null;
  metadata: Record<string, unknown>;
}

export interface BakchodsResponse {
  current_page: number;
  total_bakchods: number;
  total_pages: number;
  bakchods: Bakchod[];
}

export interface BakchodGroup {
  group_id: string;
  name: string | null;
  chat_type: ChatType;
  created: string;
  updated: string;
}

export function useBakchods(pageNumber: number = 1, search: string = "") {
  return useQuery({
    queryKey: ["bakchods", "list", pageNumber, search],
    queryFn: () => {
      const params = new URLSearchParams({ page_number: String(pageNumber) });
      if (search) params.set("search", search);
      return api.get<BakchodsResponse>(`/api/bakchods?${params}`);
    },
    placeholderData: keepPreviousData,
  });
}

export function useBakchod(tgId: string) {
  return useQuery({
    queryKey: ["bakchods", tgId],
    queryFn: () => api.get<Bakchod>(`/api/bakchods/${tgId}`),
    enabled: !!tgId,
  });
}

export function useBakchodGroups(tgId: string) {
  return useQuery({
    queryKey: ["bakchods", tgId, "groups"],
    queryFn: () => api.get<BakchodGroup[]>(`/api/bakchods/${tgId}/groups`),
    enabled: !!tgId,
  });
}

export function useSetBakchodRokda() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      bakchodId,
      rokda,
    }: {
      bakchodId: string;
      rokda: string;
    }) =>
      api.post("/api/bakchod/rokda", {
        bakchod_id: bakchodId,
        rokda,
      }),
    onSuccess: (_, { bakchodId }) => {
      queryClient.invalidateQueries({ queryKey: ["bakchods", bakchodId] });
    },
  });
}

export function usePatchBakchodMetadata() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ bakchodId, patch }: { bakchodId: string; patch: MetadataPatch }) =>
      api.post<{ metadata: Record<string, unknown> }>(
        `/api/bakchods/${bakchodId}/metadata`,
        patch
      ),
    onSuccess: (_, { bakchodId }) => {
      queryClient.invalidateQueries({ queryKey: ["bakchods", bakchodId] });
    },
  });
}
