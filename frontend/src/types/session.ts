export type SessionStatus =
  | "created"
  | "transcribing"
  | "attributes_review"
  | "generating"
  | "refining"
  | "approved"
  | "completed";

export interface FacialSession {
  id: string;
  user_id: string | null;
  status: SessionStatus;
  created_at: string;
  updated_at: string;
  approved_version_id: string | null;
}

