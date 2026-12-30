export type Requirement = {request_id: string; description: string; acceptance_criteria: string[]; constraints: string[]; target_language: string};
export type Run = {request_id: string; requirement: Requirement; stage: string | null; status: string | null; executing: boolean; review_pending: boolean; can_resume: boolean; retry_stages: string[]; suggested_retry_stage: string | null; files: Record<string,string>; records: Record<string,unknown>; stages: string[]; stage_evidence: string[]; recovery: string | null; error: string | null; errors: string[]; artifact_note: string | null};
export class ApiError extends Error {
  constructor(public status: number, public detail: unknown) {super(typeof detail === 'string' ? detail : 'Please check the highlighted fields.');}
}
export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch('/api' + path, {...options, headers: {'Content-Type':'application/json', ...options?.headers}});
  const data = await response.json();
  if (!response.ok) throw new ApiError(response.status, data.detail);
  return data as T;
}
