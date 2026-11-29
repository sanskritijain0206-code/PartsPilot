import axios from 'axios';
import {
  HealthStatus,
  ReviewSummary,
  ReviewDetail,
  ReviewProgress,
  ReviewReport,
  Finding,
  BOMRecord,
  BOMVerificationSummary,
  GitHubIssueDraft,
} from '../types';

const api = axios.create({
  baseURL: '/api/v1',
  headers: {
    'Content-Type': 'application/json',
  },
});

export const apiService = {
  // Health
  getHealth: async (): Promise<HealthStatus> => {
    const res = await api.get<HealthStatus>('/health');
    return res.data;
  },

  // Reviews
  listReviews: async (skip = 0, limit = 50): Promise<ReviewSummary[]> => {
    const res = await api.get<ReviewSummary[]>(`/reviews?skip=${skip}&limit=${limit}`);
    return res.data;
  },

  getReview: async (reviewId: string): Promise<ReviewDetail> => {
    const res = await api.get<ReviewDetail>(`/reviews/${reviewId}`);
    return res.data;
  },

  createReview: async (payload: { repo_url: string; commit_sha?: string }): Promise<ReviewSummary> => {
    const res = await api.post<ReviewSummary>('/reviews', payload);
    return res.data;
  },

  startReview: async (
    reviewId: string,
    payload?: { run_sandbox?: boolean; llm_provider?: string }
  ): Promise<any> => {
    const res = await api.post(`/reviews/${reviewId}/start`, payload || { run_sandbox: true, llm_provider: 'mock' });
    return res.data;
  },

  cancelReview: async (reviewId: string): Promise<any> => {
    const res = await api.post(`/reviews/${reviewId}/cancel`);
    return res.data;
  },

  getReviewProgress: async (reviewId: string): Promise<ReviewProgress> => {
    const res = await api.get<ReviewProgress>(`/reviews/${reviewId}/progress`);
    return res.data;
  },

  getReviewReport: async (reviewId: string): Promise<ReviewReport> => {
    const res = await api.get<ReviewReport>(`/reviews/${reviewId}/report`);
    return res.data;
  },

  getReviewClaims: async (reviewId: string): Promise<any> => {
    const res = await api.get(`/agent/reviews/${reviewId}/claims`);
    return res.data;
  },

  // Findings
  getFindings: async (reviewId: string, severity?: string, category?: string): Promise<Finding[]> => {
    let url = `/reviews/${reviewId}/findings`;
    const params = new URLSearchParams();
    if (severity) params.append('severity', severity);
    if (category) params.append('category', category);
    if (params.toString()) url += `?${params.toString()}`;
    const res = await api.get<Finding[]>(url);
    return res.data;
  },

  updateFinding: async (
    findingId: string,
    payload: {
      title?: string;
      description?: string;
      severity?: string;
      reviewer_status?: string;
      reviewer_notes?: string;
    }
  ): Promise<Finding> => {
    const res = await api.patch<Finding>(`/findings/${findingId}`, payload);
    return res.data;
  },

  // BOM
  getBOMRecords: async (reviewId: string): Promise<BOMRecord[]> => {
    const res = await api.get<BOMRecord[]>(`/reviews/${reviewId}/bom`);
    return res.data;
  },

  getBOMVerification: async (reviewId: string): Promise<BOMVerificationSummary> => {
    const res = await api.get<BOMVerificationSummary>(`/reviews/${reviewId}/bom/verification`);
    return res.data;
  },

  // GitHub Issues
  getIssueDrafts: async (reviewId: string): Promise<GitHubIssueDraft[]> => {
    const res = await api.get<GitHubIssueDraft[]>(`/reviews/${reviewId}/github/drafts`);
    return res.data;
  },

  updateIssueDraft: async (
    draftId: string,
    payload: { title?: string; body?: string; labels?: string[] }
  ): Promise<GitHubIssueDraft> => {
    const res = await api.patch<GitHubIssueDraft>(`/github/drafts/${draftId}`, payload);
    return res.data;
  },

  approveIssueDraft: async (draftId: string): Promise<GitHubIssueDraft> => {
    const res = await api.post<GitHubIssueDraft>(`/github/drafts/${draftId}/approve`);
    return res.data;
  },

  publishIssueDraft: async (draftId: string): Promise<GitHubIssueDraft> => {
    const res = await api.post<GitHubIssueDraft>(`/github/drafts/${draftId}/publish`);
    return res.data;
  },

  // Reviewer checkpoint decision
  submitDecision: async (reviewId: string, action: string, notes?: string): Promise<ReviewDetail> => {
    const res = await api.post<ReviewDetail>(`/reviews/${reviewId}/decision`, { action, notes });
    return res.data;
  },

  // Standalone Repo Analyzer
  analyzeRepository: async (payload: { repo_path?: string; repo_url?: string }): Promise<any> => {
    const res = await api.post('/repository/analyze', payload);
    return res.data;
  },

  // ===========================================================================
  // HARDWARE INVENTORY APIS
  // ===========================================================================
  getInventory: async (category?: string, search?: string): Promise<any[]> => {
    let url = '/inventory';
    const params = new URLSearchParams();
    if (category) params.append('category', category);
    if (search) params.append('search', search);
    if (params.toString()) url += `?${params.toString()}`;
    const res = await api.get(url);
    return res.data;
  },

  createInventoryItem: async (payload: any): Promise<any> => {
    const res = await api.post('/inventory', payload);
    return res.data;
  },

  updateInventoryItem: async (id: string, payload: any): Promise<any> => {
    const res = await api.put(`/inventory/${id}`, payload);
    return res.data;
  },

  deleteInventoryItem: async (id: string): Promise<void> => {
    await api.delete(`/inventory/${id}`);
  },

  clearInventory: async (): Promise<any> => {
    const res = await api.delete('/inventory');
    return res.data;
  },

  importInventory: async (payload: { items?: any[]; raw_content?: string }): Promise<any> => {
    const res = await api.post('/inventory/import', payload);
    return res.data;
  },

  // ===========================================================================
  // CATALOG APIS
  // ===========================================================================
  getCatalog: async (category?: string, search?: string): Promise<any[]> => {
    let url = '/catalog';
    const params = new URLSearchParams();
    if (category) params.append('category', category);
    if (search) params.append('search', search);
    if (params.toString()) url += `?${params.toString()}`;
    const res = await api.get(url);
    return res.data;
  },

  lookupCatalogMatch: async (query: string): Promise<any> => {
    const res = await api.get(`/catalog/match/lookup?query=${encodeURIComponent(query)}`);
    return res.data;
  },

  // ===========================================================================
  // HARDWARE PROJECT GENERATION & VERIFICATION APIS
  // ===========================================================================
  generateProjects: async (payload: {
    target_board?: string;
    difficulty?: string;
    include_one_part_away?: boolean;
    max_candidates?: number;
  }): Promise<any> => {
    const res = await api.post('/projects/generate', payload);
    return res.data;
  },

  listProjects: async (params?: {
    feasibility?: string;
    is_one_part_away?: boolean;
    is_saved?: boolean;
    approved?: boolean;
    search?: string;
  }): Promise<any[]> => {
    let url = '/projects';
    if (params) {
      const q = new URLSearchParams();
      if (params.feasibility) q.append('feasibility', params.feasibility);
      if (params.is_one_part_away !== undefined) q.append('is_one_part_away', String(params.is_one_part_away));
      if (params.is_saved !== undefined) q.append('is_saved', String(params.is_saved));
      if (params.approved !== undefined) q.append('approved', String(params.approved));
      if (params.search) q.append('search', params.search);
      if (q.toString()) url += `?${q.toString()}`;
    }
    const res = await api.get(url);
    return res.data;
  },

  getProject: async (projectId: string): Promise<any> => {
    const res = await api.get(`/projects/${projectId}`);
    return res.data;
  },

  verifyProject: async (projectId: string): Promise<any> => {
    const res = await api.post(`/projects/${projectId}/verify`);
    return res.data;
  },

  generateProjectCode: async (projectId: string): Promise<any> => {
    const res = await api.post(`/projects/${projectId}/generate-code`);
    return res.data;
  },

  buildProject: async (projectId: string): Promise<any> => {
    const res = await api.post(`/projects/${projectId}/build`);
    return res.data;
  },

  approveProject: async (projectId: string, approved: boolean, notes?: string): Promise<any> => {
    const res = await api.post(`/projects/${projectId}/approve`, { approved, notes });
    return res.data;
  },

  saveProject: async (projectId: string, is_saved: boolean): Promise<any> => {
    const res = await api.post(`/projects/${projectId}/save`, { is_saved });
    return res.data;
  },

  deleteProject: async (projectId: string): Promise<void> => {
    await api.delete(`/projects/${projectId}`);
  },

  getProjectReport: async (projectId: string): Promise<any> => {
    const res = await api.get(`/projects/${projectId}/report`);
    return res.data;
  },
};
