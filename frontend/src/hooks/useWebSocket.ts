import { useEffect, useRef, useCallback } from "react";
import { useBoardStore } from "@/store/boardStore";
import type { CardData, ActionItemData, Participant } from "@/types";

const WS_URL = import.meta.env.VITE_WS_URL || `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}`;

export function useWebSocket(slug: string | undefined, token: string, displayName: string | null) {
  const wsRef = useRef<WebSocket | null>(null);
  const store = useBoardStore();
  const avatarTimeouts = useRef<Record<string, ReturnType<typeof setTimeout>>>({});

  useEffect(() => {
    if (!slug || !token) return;

    const ws = new WebSocket(`${WS_URL}/ws/${slug}?token=${token}`);
    wsRef.current = ws;

    ws.onopen = () => {
      store.setConnected(true);
      // Send display name after connecting
      if (displayName) {
        ws.send(JSON.stringify({ type: "set_display_name", data: { display_name: displayName } }));
      }
    };
    ws.onclose = () => {
      store.setConnected(false);
      // Reconnect after 2s
      setTimeout(() => {
        if (wsRef.current === ws) {
          wsRef.current = null;
        }
      }, 2000);
    };

    ws.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      switch (msg.type) {
        case "board_state":
          store.setBoard(msg.data);
          break;
        case "card_added":
        case "card_updated":
          store.addCard(msg.data as CardData);
          break;
        case "cards_merged":
          store.mergeCards(
            msg.data.source_id,
            msg.data.target_id,
            msg.data.target_text
          );
          break;
        case "card_ungrouped":
          store.ungroupCard(
            msg.data.source as CardData,
            msg.data.target as CardData
          );
          break;
        case "phase_changed":
          store.setPhase(msg.data.phase);
          store.setTimerHasStarted(false);
          store.clearAllDragging();
          break;
        case "hide_authors_updated":
          store.setHideAuthors(msg.data.hide_authors);
          break;
        case "your_votes":
          store.setMyVotes(msg.data.card_ids);
          break;
        case "timer_started":
          store.setTimerRemaining(msg.data.seconds);
          store.setTimerActive(true);
          store.setTimerHasStarted(true);
          break;
        case "timer_update":
          store.setTimerRemaining(msg.data.remaining);
          break;
        case "timer_finished":
        case "timer_stopped":
          store.setTimerRemaining(null);
          store.setTimerActive(false);
          break;
        case "action_added":
          store.addActionItem(msg.data as ActionItemData);
          break;
        case "action_updated":
          store.updateActionItem(msg.data as ActionItemData);
          break;
        case "participants_updated":
          store.setParticipants(msg.data.participants as Participant[]);
          break;
        case "card_drag_started":
          store.setCardDragging(msg.data.card_id, msg.data.user_token);
          if (msg.data.color) store.setDragColor(msg.data.color);
          break;
        case "card_drag_ended":
          store.clearCardDragging(msg.data.card_id);
          store.setDragColor(null);
          break;
        case "card_drag_over":
          store.setDropTargetCard(msg.data.card_id ?? null);
          if (msg.data.color) store.setDragColor(msg.data.color);
          break;
        case "reaction":
          store.addReaction(msg.data.emoji);
          if (msg.data.token) {
            const t = msg.data.token;
            const isActive = t in avatarTimeouts.current;
            if (isActive) clearTimeout(avatarTimeouts.current[t]);
            store.setAvatarEmoji(t, msg.data.emoji, isActive);
            const duration = isActive ? 300 : 400;
            avatarTimeouts.current[t] = setTimeout(() => {
              store.clearAvatarEmoji(t);
              delete avatarTimeouts.current[t];
            }, duration);
          }
          break;
      }
    };

    return () => {
      ws.close();
      wsRef.current = null;
    };
  }, [slug, token, displayName]);

  const send = useCallback(
    (type: string, data: Record<string, unknown>) => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type, data }));
      }
    },
    []
  );

  return { send };
}
