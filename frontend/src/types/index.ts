export interface ColumnData {
  id: string;
  name: string;
  position: number;
}

export interface CardData {
  id: string;
  column_id: string;
  text: string;
  author_token: string;
  merged_into_id: string | null;
  position: number;
  vote_count: number;
  created_at: string;
}

export interface ActionItemData {
  id: string;
  text: string;
  position: number;
  created_at: string;
}

export interface Participant {
  token: string;
  display_name: string;
  votes_used?: number;
}

export type Phase = "WRITING" | "GROUPING" | "VOTING" | "ACTIONS";

export interface BoardData {
  id: string;
  slug: string;
  name: string;
  phase: Phase;
  timer_seconds: number | null;
  timer_started_at: string | null;
  votes_per_user: number;
  allow_multi_vote: boolean;
  allow_self_vote: boolean;
  hide_authors: boolean;
  created_at: string;
  columns: ColumnData[];
  cards: CardData[];
  action_items: ActionItemData[];
}

export interface WsMessage {
  type: string;
  data: Record<string, unknown>;
}
