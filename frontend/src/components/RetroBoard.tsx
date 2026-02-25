import { useParams, useNavigate } from "react-router-dom";
import { useMemo, useState, useEffect, useRef } from "react";
import { Kanban } from "react-kanban-kit";
import type { BoardData as KanbanBoardData } from "react-kanban-kit";
import type { CardData } from "@/types";

import { useBoardStore } from "@/store/boardStore";
import { useWebSocket } from "@/hooks/useWebSocket";
import { getUserToken, getDisplayName, setDisplayName as saveDisplayName, saveSession } from "@/utils/helpers";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import PhaseControls from "./PhaseControls";
import ActionsPanel, { exportToMarkdown } from "./ActionsPanel";
import EmojiReactions from "./EmojiReactions";

export default function RetroBoard() {
  const { slug } = useParams<{ slug: string }>();
  const navigate = useNavigate();
  const userToken = useMemo(() => getUserToken(), []);
  const [displayName, setDisplayNameState] = useState<string | null>(null);
  const [nameInput, setNameInput] = useState(() => getDisplayName() || "");
  const { send } = useWebSocket(slug, userToken, displayName);
  const board = useBoardStore((s) => s.board);
  const myVotes = useBoardStore((s) => s.myVotes);
  const connected = useBoardStore((s) => s.connected);
  const participants = useBoardStore((s) => s.participants);
  const timerHasStarted = useBoardStore((s) => s.timerHasStarted);
  const draggedCards = useBoardStore((s) => s.draggedCards);
  const dropTargetCardId = useBoardStore((s) => s.dropTargetCardId);
  const avatarEmojis = useBoardStore((s) => s.avatarEmojis);

  // Key to force Kanban re-render after drag (prevents card swapping)
  const [kanbanKey, setKanbanKey] = useState(0);

  // Track the card currently being dragged by this user (ref to avoid re-render mid-drag)
  const myDragCardRef = useRef<string | null>(null);
  const myDropTargetRef = useRef<string | null>(null);
  const myDragColorRef = useRef<string | null>(null);

  const DRAG_COLORS = ["rgba(239,68,68,0.3)", "rgba(59,130,246,0.3)", "rgba(34,197,94,0.3)", "rgba(234,179,8,0.3)"];
  const pickDragColor = () => DRAG_COLORS[Math.floor(Math.random() * DRAG_COLORS.length)];

  const [cardInputs, setCardInputs] = useState<Record<string, string>>({});
  const [editingCardId, setEditingCardId] = useState<string | null>(null);
  const [editingCardText, setEditingCardText] = useState("");
  const [linkCopied, setLinkCopied] = useState(false);
  const [exported, setExported] = useState(false);
  // Track sub-card drag for ungroup
  const [ungroupDragCardId, setUngroupDragCardId] = useState<string | null>(null);

  // Save session to localStorage for quick re-access
  useEffect(() => {
    if (board && slug) saveSession(slug, board.name);
  }, [board?.name, slug]);

  const visibleCards = board?.cards.filter((c) => c.merged_into_id === null) ?? [];

  // Build a map of parent card ID -> merged child cards
  const mergedChildrenMap = useMemo(() => {
    if (!board) return {} as Record<string, CardData[]>;
    const map: Record<string, CardData[]> = {};
    for (const card of board.cards) {
      if (card.merged_into_id) {
        if (!map[card.merged_into_id]) map[card.merged_into_id] = [];
        map[card.merged_into_id].push(card);
      }
    }
    return map;
  }, [board?.cards]);

  // Token → display name map
  const participantNames = useMemo(() => {
    const map: Record<string, string> = {};
    for (const p of participants) map[p.token] = p.display_name;
    return map;
  }, [participants]);

  // Build a map of card_id -> author tokens (including merged children, recursively)
  const getCardAuthors = useMemo(() => {
    if (!board) return (_cardId: string) => [] as string[];
    const mergedIntoMap: Record<string, string[]> = {};
    for (const card of board.cards) {
      if (card.merged_into_id) {
        if (!mergedIntoMap[card.merged_into_id]) mergedIntoMap[card.merged_into_id] = [];
        mergedIntoMap[card.merged_into_id].push(card.id);
      }
    }
    const cardById: Record<string, typeof board.cards[0]> = {};
    for (const card of board.cards) cardById[card.id] = card;

    const collect = (cardId: string, visited = new Set<string>()): string[] => {
      if (visited.has(cardId)) return [];
      visited.add(cardId);
      const card = cardById[cardId];
      if (!card) return [];
      const tokens = [card.author_token];
      for (const childId of mergedIntoMap[cardId] ?? []) {
        tokens.push(...collect(childId, visited));
      }
      return tokens;
    };
    return (cardId: string) => {
      const tokens = collect(cardId);
      return [...new Set(tokens)];
    };
  }, [board?.cards]);

  // Build react-kanban-kit dataSource
  const dataSource: KanbanBoardData = useMemo(() => {
    if (!board) return { root: { id: "root", title: "", children: [], totalChildrenCount: 0, parentId: null } } as unknown as KanbanBoardData;
    const ds: Record<string, unknown> = {
      root: {
        id: "root",
        title: board.name,
        children: board.columns.map((c) => c.id),
        totalChildrenCount: board.columns.length,
        parentId: null,
      },
    };

    for (const col of board.columns) {
      const colCards = visibleCards
        .filter((c) => c.column_id === col.id)
        .sort((a, b) => a.position - b.position);

      ds[col.id] = {
        id: col.id,
        title: col.name,
        children: colCards.map((c) => c.id),
        totalChildrenCount: colCards.length,
        parentId: "root",
      };

      for (const card of colCards) {
        const lockedByOther = card.id in draggedCards;
        ds[card.id] = {
          id: card.id,
          title: card.text,
          parentId: col.id,
          children: [],
          totalChildrenCount: 0,
          type: "card",
          isDraggable: board.phase === "GROUPING" && !lockedByOther,
          content: {
            author_token: card.author_token,
            vote_count: card.vote_count,
            isOwn: card.author_token === userToken,
            lockedByOther,
          },
        };
      }
    }

    return ds as KanbanBoardData;
  }, [board, visibleCards, userToken, draggedCards]);

  // Display name prompt
  if (!displayName) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center p-4">
        <div className="w-full max-w-sm space-y-4 text-center">
          <h2 className="text-xl font-semibold">Join RetroBoard</h2>
          <p className="text-sm text-muted-foreground">Enter your display name to join the session</p>
          <Input
            value={nameInput}
            onChange={(e) => setNameInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && nameInput.trim()) {
                saveDisplayName(nameInput.trim());
                setDisplayNameState(nameInput.trim());
              }
            }}
            placeholder="Your name"
            autoFocus
          />
          <Button
            className="w-full"
            disabled={!nameInput.trim()}
            onClick={() => {
              saveDisplayName(nameInput.trim());
              setDisplayNameState(nameInput.trim());
            }}
          >
            Join Board
          </Button>
        </div>
      </div>
    );
  }

  if (!board) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <p className="text-lg text-muted-foreground">
          {connected ? "Loading board..." : "Connecting..."}
        </p>
      </div>
    );
  }

  const isGrouping = board.phase === "GROUPING";
  const isVoting = board.phase === "VOTING";
  const isActions = board.phase === "ACTIONS";

  const votesUsed = myVotes.length;
  const votesLeft = board.votes_per_user - votesUsed;

  const handleCardMove = (move: {
    cardId: string;
    fromColumnId: string;
    toColumnId: string;
    taskAbove: string | null;
    taskBelow: string | null;
  }) => {
    if (isGrouping) {
      const targetId = move.taskAbove || move.taskBelow;
      if (targetId && targetId !== move.cardId) {
        send("merge_cards", {
          source_id: move.cardId,
          target_id: targetId,
        });
      }
    }
    // Force re-render to snap cards back to their server-side positions
    setKanbanKey((k) => k + 1);
  };

  const handleCardDndStateChange = (info: { state: { type: string }; card?: { id: string } }) => {
    if (!isGrouping) return;
    if (info.state.type === "is-dragging" && info.card) {
      if (myDragCardRef.current === info.card.id) return;
      myDragCardRef.current = info.card.id;
      const color = pickDragColor();
      myDragColorRef.current = color;
      send("drag_start", { card_id: info.card.id, color });
      useBoardStore.getState().setDragColor(color);
    } else if (info.state.type === "is-over" && info.card) {
      if (myDropTargetRef.current !== info.card.id) {
        myDropTargetRef.current = info.card.id;
        send("drag_over", { card_id: info.card.id, color: myDragColorRef.current });
        useBoardStore.getState().setDropTargetCard(info.card.id);
      }
    } else if (info.state.type === "idle" && info.card) {
      if (info.card.id === myDragCardRef.current) {
        send("drag_end", { card_id: myDragCardRef.current });
        myDragCardRef.current = null;
        myDropTargetRef.current = null;
        myDragColorRef.current = null;
        useBoardStore.getState().setDropTargetCard(null);
        useBoardStore.getState().setDragColor(null);
      } else if (info.card.id === myDropTargetRef.current) {
        myDropTargetRef.current = null;
        send("drag_over", { card_id: null });
        useBoardStore.getState().setDropTargetCard(null);
      }
    }
  };

  const handleAddCard = (columnId: string) => {
    const text = cardInputs[columnId]?.trim();
    if (!text) return;
    send("add_card", { column_id: columnId, text });
    setCardInputs((prev) => ({ ...prev, [columnId]: "" }));
  };

  const handleVote = (cardId: string) => {
    if (myVotes.includes(cardId) && !board.allow_multi_vote) {
      send("unvote", { card_id: cardId });
    } else {
      send("vote", { card_id: cardId });
    }
  };

  const configMap = {
    card: {
      render: ({
        data,
      }: {
        data: {
          id: string;
          title: string;
          content?: {
            author_token: string;
            vote_count: number;
            isOwn: boolean;
            lockedByOther?: boolean;
          };
        };
      }) => {
        const isOwn = data.content?.isOwn || false;
        const voteCount = data.content?.vote_count || 0;
        const myVoteCount = myVotes.filter((id) => id === data.id).length;
        const isVoted = myVoteCount > 0;
        const isEditing = editingCardId === data.id;
        const lockedByOther = data.content?.lockedByOther || false;
        const isDropTarget = isGrouping && dropTargetCardId === data.id;
        const isDraggedByOther = data.id in draggedCards;
        const tintColor = (isDropTarget || isDraggedByOther) ? useBoardStore.getState().dragColor : null;

        const showAuthors = !board.hide_authors;
        const authorNames = showAuthors
          ? getCardAuthors(data.id)
              .map((t) => participantNames[t] || "Unknown")
              .filter((v, i, a) => a.indexOf(v) === i)
          : [];

        const startEditing = (e: React.MouseEvent) => {
          if (!isOwn || board.phase !== "WRITING") return;
          e.stopPropagation();
          setEditingCardId(data.id);
          setEditingCardText(data.title);
        };

        const saveEdit = () => {
          const trimmed = editingCardText.trim();
          if (trimmed && trimmed !== data.title) {
            send("update_card", { card_id: data.id, text: trimmed });
          }
          setEditingCardId(null);
          setEditingCardText("");
        };

        return (
          <div
            className={cn(
              "rounded-lg border bg-card p-3 text-sm shadow-sm transition-colors overflow-hidden break-words relative",
              isOwn && board.phase === "WRITING" && "border-primary/30 bg-primary/5",
              isVoted && isVoting && "border-primary ring-1 ring-primary/30",
              isVoting && "cursor-pointer hover:bg-accent",
              board.phase === "WRITING" && !isOwn && "blur-sm select-none",
              board.phase === "WRITING" && isOwn && "cursor-text",
              lockedByOther && "opacity-50 cursor-not-allowed ring-1 ring-yellow-400/50"
            )}
            onClick={(e) => isVoting ? handleVote(data.id) : startEditing(e)}
          >
            {tintColor && (
              <div
                className="absolute inset-0 rounded-lg pointer-events-none z-10"
                style={{ backgroundColor: tintColor }}
              />
            )}
            {showAuthors && authorNames.length > 0 && (
              <div className="text-xs text-muted-foreground font-medium mb-1.5">
                {authorNames.join(", ")}
              </div>
            )}
            {isEditing ? (
              <Textarea
                value={editingCardText}
                onChange={(e) => setEditingCardText(e.target.value)}
                onBlur={saveEdit}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    saveEdit();
                  }
                  if (e.key === "Escape") {
                    setEditingCardId(null);
                    setEditingCardText("");
                  }
                }}
                rows={3}
                className="text-sm resize-none -m-1"
                autoFocus
                onClick={(e) => e.stopPropagation()}
              />
            ) : (
              <div>
                {data.title.split("\n").map((line, i) => (
                  <div
                    key={i}
                    className={line.trim() === "───" ? "text-center text-muted-foreground my-1" : ""}
                  >
                    {line}
                  </div>
                ))}
              </div>
            )}

            {isActions && voteCount > 0 && (
              <div className="mt-1.5">
                <Badge variant="secondary" className="text-xs">
                  👍 {voteCount}
                </Badge>
              </div>
            )}

            {isVoting && (
              <div className={cn(
                "absolute top-1.5 right-2 text-xs",
                isVoted ? "text-primary font-medium" : "text-muted-foreground"
              )}>
                {isVoted
                  ? `✓ voted${board.allow_multi_vote && myVoteCount > 1 ? ` (${myVoteCount})` : ""}`
                  : "vote"}
              </div>
            )}

            {/* Merged children – draggable chips for ungrouping */}
            {isGrouping && (mergedChildrenMap[data.id]?.length ?? 0) > 0 && (
              <div className="mt-2 pt-2 border-t border-dashed border-border/60 space-y-1">
                <div className="text-[10px] uppercase tracking-wider text-muted-foreground font-semibold flex items-center gap-1">
                  <span>🔗</span>
                  {mergedChildrenMap[data.id].length} merged
                </div>
                {mergedChildrenMap[data.id].map((child: CardData) => (
                  <div
                    key={child.id}
                    draggable
                    onDragStart={(e) => {
                      e.stopPropagation();
                      e.dataTransfer.setData("application/x-ungroup-card", child.id);
                      e.dataTransfer.effectAllowed = "move";
                      setTimeout(() => setUngroupDragCardId(child.id), 0);
                    }}
                    onDragEnd={() => setUngroupDragCardId(null)}
                    className="flex items-center gap-1.5 px-2 py-1 rounded-md text-xs bg-muted/80 border border-border/40 cursor-grab hover:bg-muted active:cursor-grabbing transition-colors group"
                  >
                    <span className="text-muted-foreground text-[10px] shrink-0">⋮⋮</span>
                    <span className="truncate flex-1">{child.text.split("\n───\n")[0]}</span>
                    <span className="text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity text-[10px] shrink-0" title="Drag to ungroup">↗</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        );
      },
      isDraggable: isGrouping,
    },
  };

  const shareUrl = window.location.href.split("#")[0];

  const handleExport = () => {
    if (!board) return;
    const md = exportToMarkdown(board, participants);
    const blob = new Blob([md], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${board.name.replace(/[^a-zA-Z0-9-_ ]/g, "")}.md`;
    a.click();
    URL.revokeObjectURL(url);
    setExported(true);
    setTimeout(() => setExported(false), 2000);
  };

  return (
    <div className="h-screen flex flex-col bg-background">
      <EmojiReactions />
      {/* Header */}
      <header className="border-b bg-card px-4 py-3 flex items-center justify-between">
        <h1 className="text-lg font-semibold">🔄 {board.name}</h1>
        <div className="flex items-center gap-3">
          {/* Participants */}
          {participants.length > 0 && (
            <TooltipProvider delayDuration={200}>
              <div className="flex items-center gap-1.5">
                <Tooltip>
                  <TooltipTrigger asChild>
                    <span className="text-xs text-muted-foreground cursor-default">👥</span>
                  </TooltipTrigger>
                  <TooltipContent>
                    <ul className="text-xs space-y-0.5">
                      {participants.map((p) => {
                        const votesRemaining = isVoting && p.votes_used !== undefined
                          ? board.votes_per_user - p.votes_used
                          : null;
                        return (
                          <li key={p.token}>
                            {p.display_name}{p.token === userToken ? " (you)" : ""}
                            {votesRemaining !== null && ` — ${votesRemaining} vote${votesRemaining !== 1 ? "s" : ""} left`}
                          </li>
                        );
                      })}
                    </ul>
                  </TooltipContent>
                </Tooltip>
                <div className="flex -space-x-1">
                  {participants.map((p) => {
                    const doneVoting = isVoting && p.votes_used !== undefined && p.votes_used >= board.votes_per_user;
                    const votesRemaining = isVoting && p.votes_used !== undefined
                      ? board.votes_per_user - p.votes_used
                      : null;
                    const avatarEmojiData = avatarEmojis[p.token];
                    return (
                      <Tooltip key={p.token}>
                        <TooltipTrigger asChild>
                          <span
                            className={cn(
                              "relative inline-flex items-center justify-center size-7 rounded-full text-xs font-medium border-2 border-background cursor-default",
                              doneVoting
                                ? "bg-green-600 text-white"
                                : p.token === userToken
                                  ? "bg-primary text-primary-foreground"
                                  : "bg-secondary text-secondary-foreground"
                            )}
                          >
                            {p.display_name.charAt(0).toUpperCase()}
                            {avatarEmojiData && (
                              <span
                                key={avatarEmojiData.animKey}
                                className={cn(
                                  "absolute inset-0 flex items-center justify-center rounded-full bg-background text-sm",
                                  avatarEmojiData.skipFadeIn ? "avatar-emoji-swap" : "avatar-emoji-pop"
                                )}
                              >
                                {avatarEmojiData.emoji}
                              </span>
                            )}
                          </span>
                        </TooltipTrigger>
                        <TooltipContent>
                          {p.display_name}
                          {votesRemaining !== null && ` — ${votesRemaining} vote${votesRemaining !== 1 ? "s" : ""} left`}
                        </TooltipContent>
                      </Tooltip>
                    );
                  })}
                </div>
                <span className="text-xs text-muted-foreground">{participants.length}</span>
              </div>
            </TooltipProvider>
          )}
          {isVoting && (
            <Badge variant={votesLeft === 0 ? "secondary" : "default"}>
              Votes left: {votesLeft}
            </Badge>
          )}
          {isVoting && board.allow_multi_vote && votesUsed > 0 && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => send("clear_votes", {})}
            >
              ↺ Clear Votes
            </Button>
          )}
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              navigator.clipboard.writeText(shareUrl);
              setLinkCopied(true);
              setTimeout(() => setLinkCopied(false), 2000);
            }}
          >
            {linkCopied ? "✓ Link Copied!" : "📋 Copy Link"}
          </Button>
          {board.phase === "ACTIONS" && (
            <Button variant="outline" size="sm" onClick={handleExport}>
              {exported ? "✓ Downloaded" : "📥 Export"}
            </Button>
          )}
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button variant="outline" size="sm">
                + New Board
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Start a new board?</AlertDialogTitle>
                <AlertDialogDescription>
                  You will leave the current retro session. You can always rejoin using the board link.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction onClick={() => navigate("/")}>
                  Start New Board
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
          {!connected && (
            <Badge variant="destructive">⚠ Disconnected</Badge>
          )}
        </div>
      </header>

      {/* Phase Controls (board master only) */}
      <PhaseControls send={send} slug={slug || ""} />

      {/* Kanban Board */}
      <div className="flex-1 overflow-auto p-4">
        <div className={cn("inline-flex gap-4 items-start", isGrouping && "grouping-phase")}>
        <Kanban
          key={kanbanKey}
          dataSource={dataSource}
          configMap={configMap}
          onCardMove={handleCardMove}
          onCardDndStateChange={handleCardDndStateChange}
          viewOnly={!isGrouping}
          renderColumnHeader={(column: { id: string; title: string; totalChildrenCount: number }) => (
            <div className="px-3 py-2.5 font-semibold text-sm border-b flex items-center justify-between">
              <span>{column.title}</span>
              <Badge variant="secondary" className="text-xs">
                {column.totalChildrenCount}
              </Badge>
            </div>
          )}
          renderColumnFooter={(column: { id: string }) =>
            board.phase === "WRITING" ? (
              <div className="p-2">
                {timerHasStarted ? (
                  <div className="flex flex-col gap-1.5">
                    <Textarea
                      value={cardInputs[column.id] || ""}
                      onChange={(e) =>
                        setCardInputs((prev) => ({
                          ...prev,
                          [column.id]: e.target.value,
                        }))
                      }
                      onKeyDown={(e) => {
                        if (e.key === "Enter" && !e.shiftKey) {
                          e.preventDefault();
                          handleAddCard(column.id);
                        }
                      }}
                      placeholder="Add a card..."
                      rows={5}
                      className="text-sm resize-none"
                    />
                    <Button
                      variant="outline"
                      size="sm"
                      className="shrink-0 h-8"
                      onClick={() => handleAddCard(column.id)}
                    >
                      + Add Card
                    </Button>
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground text-center py-1">
                    Waiting for timer to start…
                  </p>
                )}
              </div>
            ) : null
          }
          columnWrapperStyle={() => ({
            background: "var(--color-muted)",
            borderRadius: "var(--radius-lg)",
            width: 320,
            minWidth: 320,
            maxWidth: 320,
            border: "1px solid var(--color-border)",
          })}
          cardsGap={8}
        />
        <ActionsPanel send={send} />
        </div>
      </div>

      {/* Ungroup drop overlay — shown when dragging a merged sub-card */}
      {ungroupDragCardId && (
        <div
          className="fixed inset-0 z-[100] bg-background/30 backdrop-blur-[1px] flex items-end justify-center pb-16 pointer-events-auto"
          onDragOver={(e) => {
            e.preventDefault();
            e.dataTransfer.dropEffect = "move";
          }}
          onDrop={(e) => {
            e.preventDefault();
            const cardId = e.dataTransfer.getData("application/x-ungroup-card");
            if (cardId) {
              send("ungroup_card", { card_id: cardId });
            }
            setUngroupDragCardId(null);
          }}
        >
          <div className="text-sm font-medium text-primary px-6 py-4 border-2 border-dashed border-primary/50 rounded-xl bg-background shadow-lg animate-in fade-in slide-in-from-bottom-4 duration-200">
            Drop here to ungroup card
          </div>
        </div>
      )}
    </div>
  );
}
