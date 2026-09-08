export interface FacialAttributes {
  age_group: string | null; gender: string | null; face_shape: string | null; skin_tone: string | null;
  hair: { length: string | null; style: string | null; color: string | null; texture: string | null };
  eyes: { size: string | null; shape: string | null; color: string | null };
  eyebrows: { thickness: string | null; shape: string | null };
  nose: { size: string | null; width: string | null; shape: string | null };
  lips: { size: string | null; shape: string | null };
  facial_hair: { type: string | null; color: string | null };
  accessories: string[]; visible_marks: string[]; free_text_notes: string[];
}
export interface Recording { id: string; session_id: string; recording_type: string; created_at: string }
export interface Transcript {
  id: string; session_id: string; recording_id: string; raw_text: string;
  corrected_text: string | null; confirmed: boolean; transcript_type: string; created_at: string;
}
export interface AttributeState {
  id: string; session_id: string; transcript_id: string | null; version_number: number;
  attributes_json: FacialAttributes; conflicts: string[]; warnings: string[]; confirmed: boolean;
}
export interface GeneratedImage {
  id: string; session_id: string; version_number: number; seed: number;
  prompt: string; negative_prompt: string; image_url: string;
  generation_metadata: { mode: string; model: string; width: number; height: number };
  transcript: Transcript | null; attributes: FacialAttributes | null;
}
export interface WorkflowState {
  mock_mode: boolean;
  recording: Recording | null; transcript: Transcript | null;
  attributes: AttributeState | null; image: GeneratedImage | null; status: string;
}
