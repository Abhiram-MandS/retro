import { create } from "zustand";
import type {
  BoardData,
  CardData,
  Phase,
  ActionItemData,
  Participant,
} from "@/types";

export interface FlyingReaction {
  id: string;
  emoji: string;
  left: number;
}

interface BoardState {
  board: BoardData | null;
  myVotes: string[];
  timerRemaining: number | null;
  timerActive: boolean;
  timerHasStarted: boolean;
  connected: boolean;
  participants: Participant[];
  // card_id -> user_token for cards being dragged by other users
  draggedCards: Record<string, string>;
  dropTargetCardId: string | null;
  dragColor: string | null;
  reactions: FlyingReaction[];
  // token -> emoji for temporary avatar override
  avatarEmojis: Record<string, { emoji: string; animKey: string; skipFadeIn: boolean }>;

  setBoard: (board: BoardData) => void;
  setPhase: (phase: Phase) => void;
  setHideAuthors: (hide: boolean) => void;
  addCard: (card: CardData) => void;
  updateCard: (card: CardData) => void;
  mergeCards: (sourceId: string, targetId: string, targetText: string) => void;
  ungroupCard: (source: CardData, target: CardData) => void;
  setMyVotes: (cardIds: string[]) => void;
  setTimerRemaining: (remaining: number | null) => void;
  setTimerActive: (active: boolean) => void;
  setTimerHasStarted: (started: boolean) => void;
  addActionItem: (item: ActionItemData) => void;
  updateActionItem: (item: ActionItemData) => void;
  setConnected: (connected: boolean) => void;
  setParticipants: (participants: Participant[]) => void;
  setCardDragging: (cardId: string, userToken: string) => void;
  clearCardDragging: (cardId: string) => void;
  clearAllDragging: () => void;
  setDropTargetCard: (cardId: string | null) => void;
  setDragColor: (color: string | null) => void;
  addReaction: (emoji: string) => void;
  removeReaction: (id: string) => void;
  setAvatarEmoji: (token: string, emoji: string, skipFadeIn: boolean) => void;
  clearAvatarEmoji: (token: string) => void;
}

export const useBoardStore = create<BoardState>((set) => ({
  board: null,
  myVotes: [],
  timerRemaining: null,
  timerActive: false,
  timerHasStarted: false,
  connected: false,
  participants: [],
  draggedCards: {},
  dropTargetCardId: null,
  dragColor: null,
  reactions: [],
  avatarEmojis: {},

  setBoard: (board) => set({
    board,
    timerRemaining: null,
    timerActive: !!board.timer_started_at,
    timerHasStarted: !!board.timer_started_at,
    myVotes: [],
    draggedCards: {},
  }),

  setPhase: (phase) =>
    set((state) => ({
      board: state.board ? { ...state.board, phase } : null,
    })),

  setHideAuthors: (hide) =>
    set((state) => ({
      board: state.board ? { ...state.board, hide_authors: hide } : null,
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

  ungroupCard: (source, target) =>
    set((state) => {
      if (!state.board) return state;
      return {
        board: {
          ...state.board,
          cards: state.board.cards.map((c) => {
            if (c.id === source.id) return { ...source };
            if (c.id === target.id) return { ...target };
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

  setCardDragging: (cardId, userToken) =>
    set((state) => ({
      draggedCards: { ...state.draggedCards, [cardId]: userToken },
    })),

  clearCardDragging: (cardId) =>
    set((state) => {
      const { [cardId]: _, ...rest } = state.draggedCards;
      return { draggedCards: rest };
    }),

  clearAllDragging: () => set({ draggedCards: {}, dropTargetCardId: null, dragColor: null }),

  setDropTargetCard: (cardId) => set({ dropTargetCardId: cardId }),

  setDragColor: (color) => set({ dragColor: color }),

  addReaction: (emoji) => {
    const id = `${Date.now()}-${Math.random()}`;
    const left = 20 + Math.random() * 60;
    set((state) => ({ reactions: [...state.reactions, { id, emoji, left }] }));
    setTimeout(() => {
      set((state) => ({ reactions: state.reactions.filter((r) => r.id !== id) }));
    }, 2000);
  },

  removeReaction: (id) =>
    set((state) => ({ reactions: state.reactions.filter((r) => r.id !== id) })),

  setAvatarEmoji: (token, emoji, skipFadeIn) =>
    set((state) => ({
      avatarEmojis: {
        ...state.avatarEmojis,
        [token]: { emoji, animKey: `${Date.now()}-${Math.random()}`, skipFadeIn },
      },
    })),

  clearAvatarEmoji: (token) =>
    set((state) => {
      const { [token]: _, ...rest } = state.avatarEmojis;
      return { avatarEmojis: rest };
    }),
}));
