import { useBoardStore } from "@/store/boardStore";
import type { FlyingReaction } from "@/store/boardStore";
import "./EmojiReactions.css";

export default function EmojiReactions() {
  const reactions = useBoardStore((s) => s.reactions);

  if (reactions.length === 0) return null;

  return (
    <div className="fixed inset-0 pointer-events-none z-50 overflow-hidden">
      {reactions.map((r: FlyingReaction) => (
        <span
          key={r.id}
          className="emoji-fly"
          style={{ left: `${r.left}%` }}
        >
          {r.emoji}
        </span>
      ))}
    </div>
  );
}
