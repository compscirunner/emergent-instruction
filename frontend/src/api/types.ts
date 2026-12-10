// Mirrors backend/app/services/views.py and app/domain/slides.py.

export type Phase =
  | "LOBBY"
  | "PRESENTING"
  | "THINK"
  | "SCAN"
  | "DIALOGUE"
  | "REVISE"
  | "CURATE"
  | "DISCUSSION_READY"
  | "DISCUSSION"
  | "ENDED";

export interface Excerpt {
  label: string;
  text: string;
  revised?: boolean;
}

interface SlideBase {
  title: string;
  note?: string;
}

export type SlideContent =
  | (SlideBase & { type: "anchor"; body?: string })
  | (SlideBase & { type: "question"; prompt: string })
  | (SlideBase & { type: "quote"; prompt?: string; excerpts: Excerpt[] })
  | (SlideBase & { type: "contrast"; prompt: string; excerpts: Excerpt[] })
  | (SlideBase & { type: "misconception"; statement: string; prompt: string })
  | (SlideBase & { type: "bridge"; body: string })
  | (SlideBase & { type: "experiment"; body: string })
  | (SlideBase & {
      type: "exploration";
      question: string;
      evidence?: string[];
      uncertainties?: string[];
      steps?: string[];
    })
  | (SlideBase & { type: "summary"; points: string[] })
  | (SlideBase & { type: "show_call"; excerpt: Excerpt; prompt: string; follow_up?: string })
  | (SlideBase & {
      type: "knowledge_reveal";
      question: string;
      total: number;
      bands: { label: string; count: number }[];
      concepts: { label: string; status: PublicConceptStatus }[];
      coverage?: { demonstrated: number; total: number } | null;
      prompt: string;
    });

export type PublicConceptStatus = "demonstrated" | "partial" | "mixed" | "worth_testing" | "open";

export interface KnowledgeState {
  status: "pending" | "complete" | "partial" | "unavailable" | "timeout" | "skipped" | "dismissed";
  rubric_version: number;
  provenance: string | null;
  counts: Record<string, number | boolean | Record<string, number>>;
  assessed?: number;
  public_count: number;
  coverage: { demonstrated: number; total: number } | null;
  bands: { band: string; label: string; count: number }[];
  typical_band: string | null;
  concepts: {
    id: string;
    description: string;
    counts: Record<string, number>;
    public_status: PublicConceptStatus;
  }[];
  caveat: string;
}

export interface RoomCommon {
  id: string;
  code: string;
  title: string;
  phase: Phase;
  phase_prompt: string | null;
  revision: number;
  paused: boolean;
  remaining_seconds: number | null;
  round_id: string | null;
  quiet: boolean;
  node: { id: string; title: string; type: string; question: string | null };
}

export interface PublicSlide {
  id: string;
  content: SlideContent;
}

export interface PresenterSlide extends PublicSlide {
  presenter_notes: string | null;
  provenance: string;
  move: string | null;
  source_count: number;
  index: number | null;
  total: number | null;
}

export interface Progress {
  joined: number;
  connected: number;
  eligible: number;
  submitted: number;
  abstained: number;
  dialogue_done: number;
  revised: number;
  ai_opt_out: number;
  dispositions: Partial<Record<Disposition | "not_submitted", number>>;
  revised_dispositions: Partial<Record<RevisedDisposition, number>>;
}

export interface InstructorSnapshot {
  role: "instructor";
  room: RoomCommon;
  ai: { enabled: boolean; provider: string };
  slide: PresenterSlide | null;
  next_slide: PresenterSlide | null;
  candidates: PresenterSlide[];
  cue: string | null;
  progress: Progress;
  help: { participant_id: string; alias: string; since: number }[];
  objectives: { id: string; description: string; required: boolean; covered: boolean }[];
  next_nodes: { id: string; title: string; type: string; recommended: boolean }[];
  all_nodes: { id: string; title: string; type: string }[];
  open_questions: string[];
  degraded: string | null;
  usage: { tokens_used: number; budget: number };
  knowledge: KnowledgeState | null;
}

export interface DialogueTurn {
  role: "student" | "tutor" | "system";
  text: string;
  mode: string | null;
}

export type AnswerStatus = "draft" | "submitted" | "abstained";

/** CR-004: how someone chose to respond. A pass is not wrong; not_submitted is system-set. */
export type Disposition =
  | "answered"
  | "uncertain"
  | "insufficient_information"
  | "question_unclear"
  | "premise_challenged"
  | "pass";
export type RevisedDisposition = "changed" | "retained" | "undecided" | "pass";

export type LearnerMove = "hint" | "explain_basics" | "harder";

export interface ParticipantRound {
  id: string;
  kind: "inquiry" | "retrieval";
  eligible: boolean;
  question: string | null;
  initial: {
    text: string;
    status: AnswerStatus;
    disposition: Disposition | "not_submitted" | null;
    exposure: string | null;
  } | null;
  revised: {
    text: string;
    status: AnswerStatus;
    unchanged: boolean;
    disposition: RevisedDisposition | null;
  } | null;
  dialogue: DialogueTurn[];
  dialogue_done: boolean;
  tutor_turns_left: number;
  tutor_available: boolean;
  /** Neutral name ("Classroom AI") unless the facilitator chose pseudonyms. Never a model id. */
  assistant_name: string | null;
  /** Why there is no tutor despite AI consent, e.g. no model matches a local-only choice. */
  ai_note: string | null;
  reflection_prompts: string[];
}

export type AiScope = "any" | "local";

export interface ParticipantSnapshot {
  role: "participant";
  room: RoomCommon;
  me: {
    id: string;
    alias: string;
    ai_consent: boolean;
    share_consent: boolean;
    aggregate_consent: boolean;
    ai_scope: AiScope;
    is_facilitator: boolean;
    help_requested: boolean;
  };
  slide: PublicSlide | null;
  round: ParticipantRound | null;
}

export interface ProjectionSnapshot {
  role: "projection";
  room: RoomCommon;
  slide: PublicSlide | null;
  counts: { joined: number; eligible: number; submitted: number; revised: number };
}

export type Snapshot = InstructorSnapshot | ParticipantSnapshot | ProjectionSnapshot;

export interface ServerInfo {
  ai_enabled: boolean;
  provider: "fake" | "openai" | "none" | "pool";
  ai_data_notice: string;
  /** Every place participant text may be processed, disclosed before joining (CR-002 §5.3). */
  ai_destinations: { destination: "local" | "cloud"; disclosure: string }[];
  single_model: boolean;
  /** The pool has both local and cloud models, so a local-only choice is meaningful. */
  local_only_available: boolean;
  instructor_key_required: boolean;
  retention_days: number;
}

export type CommandType =
  | "start"
  | "launch"
  | "pause"
  | "resume"
  | "extend"
  | "advance"
  | "skip_ai"
  | "next_slide"
  | "prev_slide"
  | "goto_node"
  | "end"
  | "dismiss_knowledge"
  | "quiet_on"
  | "quiet_off"
  | "note"
  | "dismiss_help";
