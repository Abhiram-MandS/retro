import { create } from "zustand";
import type {
  BoardData,
  CardData,
  Phase,
  ActionItemData,
  Participant,
} from "@/types";

interface BoardState {
  board: BoardData | null;
  myVotes: string[];
  timerRemaining: number | null;
  timerActive: boolean;
  timerHasStarted: boolean;
  connected: boolean;
  participants: Participant[];

  setBoard: (board: BoardData) => void;
  setPhase: (phase: Phase) => void;
  addCard: (card: CardData) => void;
  updateCard: (card: CardData) => void;
  mergeCards: (sourceId: string, targetId: string, targetText: string) => void;
  setMyVotes: (cardIds: string[]) => void;
  setTimerRemaining: (remaining: number | null) => void;
  setTimerActive: (active: boolean) => void;
  setTimerHasStarted: (started: boolean) => void;
  addActionItem: (item: ActionItemData) => void;
  updateActionItem: (item: ActionItemData) => void;
  setConnected: (connected: boolean) => void;
  setParticipants: (participants: Participant[]) => void;
}

export const useBoardStore = create<BoardState>((set) => ({
  board: null,
  myVotes: [],
  timerRemaining: null,
  timerActive: false,
  timerHasStarted: false,
  connected: false,
  participants: [],

  setBoard: (board) => set({ board, timerActive: !!board.timer_started_at, timerHasStarted: !!board.timer_started_at }),

  setPhase: (phase) =>
    set((state) => ({
      board: state.board ? { ...state.board, phase } : null,
    })),

  addCard: (card) =>
    set((state) => {
      if (!state.board) return state;
      const exists = state.board.cards.some((c) => c.id === card.id);
      if (exists) {
        return {
          board: {
            ...state.board,
            cards: state.board.cards.map((c) => (c.id === card.id ? card : c)),
          },
        };
      }
      return {
        board: { ...state.board, cards: [...state.board.cards, card] },
      };
    }),

  updateCard: (card) =>
    set((state) => {
      if (!state.board) return state;
      return {
        board: {
          ...state.board,
          cards: state.board.cards.map((c) => (c.id === card.id ? card : c)),
        },
      };
    }),

  mergeCards: (sourceId, targetId, targetText) =>
    set((state) => {
      if (!state.board) return state;
      return {
        board: {
          ...state.board,
          cards: state.board.cards.map((c) => {
            if (c.id === sourceId)
              return { ...c, merged_into_id: targetId };
            if (c.id === targetId) return { ...c, text: targetText };
            return c;
          }),
        },
      };
    }),

  setMyVotes: (cardIds) => set({ myVotes: cardIds }),

  setTimerRemaining: (remaining) => set({ timerRemaining: remaining }),

  setTimerActive: (active) => set({ timerActive: active }),

  setTimerHasStarted: (started) => set({ timerHasStarted: started }),

  addActionItem: (item) =>
    set((state) => {
      if (!state.board) return state;
      return {
        board: {
          ...state.board,
          action_items: [...state.board.action_items, item],
        },
      };
    }),

  updateActionItem: (item) =>
    set((state) => {
      if (!state.board) return state;
      return {
        board: {
          ...state.board,
          action_items: state.board.action_items.map((a) =>
            a.id === item.id ? item : a
          ),
        },
      };
    }),

  setConnected: (connected) => set({ connected }),

  setParticipants: (participants) => set({ participants }),
}));
