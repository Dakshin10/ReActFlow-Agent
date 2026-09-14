/**
 * frontend/types/api.ts
 * Canonical TypeScript interfaces matching backend Pydantic models.
 */

export type TaskStatus = 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED';
export type FreshnessStatus = 'FRESH' | 'AGING' | 'STALE' | 'UNKNOWN';
export type SourceAuthority = 'official' | 'partner' | 'community' | 'unknown';

export interface ResearchTask {
  task_id: string;
  task_name: string;
  category: string; // "hotels", "transport", "weather", etc.
  status: TaskStatus;
  result_summary?: string;
  assigned_agent?: string;
  retries: number;
  created_at?: string;
  completed_at?: string;
}

export interface ResearchRun {
  run_id: string;
  user_query: string;
  destinations: string[];
  categories: string[];
  status: TaskStatus;
  created_at: string;
  updated_at?: string;
  overall_completeness: number;
  category_scores: Record<string, number>;
  blocking_issues: string[];
  warnings: string[];
  recommendation?: string;
  tasks: ResearchTask[];
}

export interface EvidenceClaim {
  claim_id: string;
  entity_id: string;
  category: string;
  claim_text: string;
  structured_value: Record<string, any>;
  source: string;
  source_authority: SourceAuthority;
  retrieved_at: string;
  published_at?: string;
  confidence: number;
  evidence_excerpt: string;
  provenance: Record<string, any>;
  freshness_status: FreshnessStatus;
}

export interface VerifiedClaim {
  claim_id: string;
  entity_id: string;
  category: string;
  claim_text: string;
  structured_value: Record<string, any>;
  confidence: number;
  supporting_sources: string[];
  freshness_status: FreshnessStatus;
  authority_tier: SourceAuthority;
  primary_evidence: EvidenceClaim;
}

export interface ConflictObject {
  conflict_id: string;
  entity_id: string;
  field_name: string;
  sources: string[];
  values: any[];
  authority_comparison: Record<string, any>;
  recommended_value: any;
  reason: string;
}

export interface RecommendationExplanation {
  budget_fit: number;
  preference_match: number;
  rating_score: number;
  geographic_fit: number;
  authority_score: number;
  confidence_score: number;
  freshness_score: number;
  final_rank_score: number;
  explanation_factors: string[];
}

export interface ResearchFinding {
  finding_id: string;
  run_id: string;
  title: string;
  category: string;
  entity_id: string;
  price?: number;
  rating?: number;
  location?: string;
  distance_km?: number;
  recommendation_score?: number;
  rank_explanation?: RecommendationExplanation;
  verified_claim?: VerifiedClaim;
  raw_evidence?: EvidenceClaim;
  conflicts: ConflictObject[];
}

export type ResearchEventType =
  | 'research.started'
  | 'research.task.started'
  | 'research.task.completed'
  | 'research.task.failed'
  | 'research.claim.extracted'
  | 'research.claim.verified'
  | 'research.conflict.detected'
  | 'research.progress'
  | 'research.completed';

export interface ResearchSSEEvent {
  research_run_id: string;
  event_type: ResearchEventType;
  timestamp: string;
  sequence_id?: number;
  task_id?: string;
  payload: Record<string, any>;
}

export interface TripWorkspace {
  workspace_id: string;
  user_query: string;
  owner_session_id: string;
  share_permission: 'view' | 'edit';
  share_token: string;
  created_at: string;
  updated_at: string;
  itinerary: Record<string, any>[];
  notes: Record<string, any>[];
  disruption_alerts: Record<string, any>[];
  research_runs: string[];
}

export interface UserProfile {
  user_id: string;
  budget_style: string;
  preferred_transport: string;
  dietary_constraints: string[];
  climate_preference: string;
  accommodation_style: string;
  accessibility_requirements: string[];
  profile_source: Record<string, string>;
  updated_at: string;
}

export interface DisruptionRecoveryResponse {
  workspace_id: string;
  alert_id: string;
  status: string;
  applied_option: Record<string, any>;
  updated_itinerary: Record<string, any>[];
  message: string;
}

export interface APIErrorResponse {
  error: {
    code: string;
    message: string;
    request_id?: string;
    details?: Record<string, any>;
  };
}
