import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/lib/api-client';

export function useResearchRunQuery(runId: string | null) {
  return useQuery({
    queryKey: ['researchRun', runId],
    queryFn: () => (runId ? api.getResearchRun(runId) : null),
    enabled: !!runId,
    refetchInterval: (query) => {
      const data = query.state.data;
      if (data && (data.status === 'COMPLETED' || data.status === 'FAILED')) {
        return false;
      }
      return 2000;
    },
  });
}

export function useResearchFindingsQuery(runId: string | null) {
  return useQuery({
    queryKey: ['researchFindings', runId],
    queryFn: () => (runId ? api.getResearchFindings(runId) : []),
    enabled: !!runId,
    refetchInterval: (query) => {
      // Auto-poll findings while research is running
      return 3000;
    },
  });
}

export function useInitResearchMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      user_query: string;
      destinations?: string[];
      categories?: string[];
      constraints?: Record<string, any>;
    }) => api.initResearch(payload),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ['researchRun', data.research_run_id] });
    },
  });
}
