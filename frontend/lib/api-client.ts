import {
  ResearchRun,
  ResearchFinding,
  TripWorkspace,
  UserProfile,
  DisruptionRecoveryResponse,
  APIErrorResponse,
} from '@/types/api';

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8000';

class APIError extends Error {
  code: string;
  status: number;
  details?: Record<string, any>;

  constructor(message: string, code: string, status: number, details?: Record<string, any>) {
    super(message);
    this.name = 'APIError';
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

async function fetchJSON<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`;
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };

  const response = await fetch(url, { ...options, headers });

  if (!response.ok) {
    let errorData: APIErrorResponse | undefined;
    try {
      errorData = await response.json();
    } catch {
      // Ignore JSON parse error if response body is non-JSON
    }

    const code = errorData?.error?.code || 'UNKNOWN_ERROR';
    const message = errorData?.error?.message || `HTTP ${response.status}: ${response.statusText}`;
    const details = errorData?.error?.details;

    throw new APIError(message, code, response.status, details);
  }

  return response.json() as Promise<T>;
}

export const api = {
  // Research API
  initResearch: (data: {
    user_query: string;
    destinations?: string[];
    categories?: string[];
    constraints?: Record<string, any>;
  }) =>
    fetchJSON<{
      research_run_id: string;
      user_query: string;
      status: string;
      tasks: any[];
      created_at: string;
    }>('/api/research', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  getResearchRun: (runId: string) => fetchJSON<ResearchRun>(`/api/research/${runId}`),

  getResearchFindings: (runId: string) => fetchJSON<ResearchFinding[]>(`/api/research/${runId}/findings`),

  // Trips API
  createTrip: (data: { user_query: string; owner_session_id?: string }) =>
    fetchJSON<TripWorkspace>('/api/trips', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  getTrip: (workspaceId: string) => fetchJSON<TripWorkspace>(`/api/trips/${workspaceId}`),

  patchTrip: (
    workspaceId: string,
    data: { add_note_text?: string; share_permission?: 'view' | 'edit' }
  ) =>
    fetchJSON<TripWorkspace>(`/api/trips/${workspaceId}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    }),

  // Profile API
  getProfile: () => fetchJSON<UserProfile>('/api/profile'),

  patchProfile: (data: Partial<UserProfile>) =>
    fetchJSON<UserProfile>('/api/profile', {
      method: 'PATCH',
      body: JSON.stringify(data),
    }),

  // Disruptions API
  recoverDisruption: (
    workspaceId: string,
    data: { alert_id: string; replacement_option?: Record<string, any>; approved?: boolean }
  ) =>
    fetchJSON<DisruptionRecoveryResponse>(`/api/disruptions/${workspaceId}/recover`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),
};

export { API_BASE_URL, APIError };
