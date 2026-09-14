import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/lib/api-client';

export function useTripQuery(workspaceId: string | null) {
  return useQuery({
    queryKey: ['trip', workspaceId],
    queryFn: () => (workspaceId ? api.getTrip(workspaceId) : null),
    enabled: !!workspaceId,
  });
}

export function useCreateTripMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { user_query: string; owner_session_id?: string }) =>
      api.createTrip(payload),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ['trip', data.workspace_id] });
    },
  });
}

export function usePatchTripMutation(workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { add_note_text?: string; share_permission?: 'view' | 'edit' }) =>
      api.patchTrip(workspaceId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trip', workspaceId] });
    },
  });
}

export function useDisruptionRecoverMutation(workspaceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      alert_id: string;
      replacement_option?: Record<string, any>;
      approved?: boolean;
    }) => api.recoverDisruption(workspaceId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trip', workspaceId] });
    },
  });
}
