import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/lib/api-client';
import { UserProfile } from '@/types/api';

export function useProfileQuery() {
  return useQuery({
    queryKey: ['userProfile'],
    queryFn: () => api.getProfile(),
  });
}

export function usePatchProfileMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: Partial<UserProfile>) => api.patchProfile(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['userProfile'] });
    },
  });
}
