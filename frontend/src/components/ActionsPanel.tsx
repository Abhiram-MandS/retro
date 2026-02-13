import { useState } from "react";
import { useBoardStore } from "@/store/boardStore";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

import type { Participant } from "@/types";

interface Props {
  send: (type: string, data: Record<string, unknown>) => void;
}

export function exportToMarkdown(
  board: NonNullable<ReturnType<typeof useBoardStore.getState>["board"]>,
  participants: Participant[]
) {
  let md = `# ${board.name}\n\n`;

  // Participants
  if (participants.length > 0) {
    md += "## Participants\n\n";
    for (const p of participants) {
      md += `- ${p.display_name}\n`;
    }
    md += "\n";
  }

  const columns = [...board.columns].sort((a, b) => a.position - b.position);
  const cardsByCol = columns.map((col) =>
    board.cards
      .filter((c) => c.column_id === col.id && !c.merged_into_id)
      .sort((a, b) => b.vote_count - a.vote_count)
  );

  // Find max rows needed
  const maxRows = Math.max(...cardsByCol.map((cards) => cards.length), 0);

  // Build markdown table
  const header = "| " + columns.map((c) => c.name).join(" | ") + " |";
  const separator = "| " + columns.map(() => "---").join(" | ") + " |";
  const rows: string[] = [];
  for (let r = 0; r < maxRows; r++) {
    const cells = cardsByCol.map((cards) => {
      const card = cards[r];
      if (!card) return "";
      const text = card.text.replace(/\n/g, " ").replace(/\|/g, "\\|");
      return card.vote_count > 0 ? `${text} (${card.vote_count} 👍)` : text;
    });
    rows.push("| " + cells.join(" | ") + " |");
  }

  md += `## Board\n\n${header}\n${separator}\n${rows.join("\n")}\n`;

  if (board.action_items.length > 0) {
    md += "\n## Action Items\n\n";
    for (const item of board.action_items) {
      md += `- ${item.text}\n`;
    }
  }

  return md;
}

export default function ActionsPanel({ send }: Props) {
  const board = useBoardStore((s) => s.board);
  const [newAction, setNewAction] = useState("");

  if (!board || board.phase !== "ACTIONS") return null;

  const handleAdd = () => {
    if (!newAction.trim()) return;
    send("add_action", { text: newAction });
    setNewAction("");
  };

  return (
    <div
      style={{
        background: "var(--color-muted)",
        borderRadius: "var(--radius-lg)",
        width: 320,
        minWidth: 320,
        maxWidth: 320,
        border: "1px solid var(--color-border)",
        flexShrink: 0,
        display: "flex",
        flexDirection: "column",
      }}
    >
      <div className="px-3 py-2.5 font-semibold text-sm border-b">
        📋 Actions
      </div>
      <div className="flex-1 overflow-auto p-2 space-y-2">
        {board.action_items.map((item) => (
          <div
            key={item.id}
            className="rounded-lg border bg-card p-3 text-sm shadow-sm flex items-start gap-2"
          >
            <span className="flex-1">{item.text}</span>
            <Button
              variant="ghost"
              size="icon-xs"
              className="shrink-0 mt-0.5"
              onClick={() => {
                const text = prompt("Edit action:", item.text);
                if (text !== null) {
                  send("update_action", { action_id: item.id, text });
                }
              }}
            >
              ✏️
            </Button>
          </div>
        ))}
      </div>
      <div className="p-2 border-t">
        <div className="flex gap-1.5">
          <Input
            value={newAction}
            onChange={(e) => setNewAction(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleAdd()}
            placeholder="Add action item..."
            className="flex-1 h-8 text-sm"
          />
          <Button variant="outline" size="sm" className="h-8" onClick={handleAdd}>
            +
          </Button>
        </div>
      </div>
    </div>
  );
}
