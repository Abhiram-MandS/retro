import { useState } from "react";
import { useBoardStore } from "@/store/boardStore";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

import type { Participant } from "@/types";

interface Props {
  send: (type: string, data: Record<string, unknown>) => void;
}

function exportToMarkdown(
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
  const participants = useBoardStore((s) => s.participants);
  const [newAction, setNewAction] = useState("");
  const [exported, setExported] = useState(false);

  if (!board || board.phase !== "ACTIONS") return null;

  const handleAdd = () => {
    if (!newAction.trim()) return;
    send("add_action", { text: newAction });
    setNewAction("");
  };

  const handleExport = () => {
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
    <Card className="mx-4 mb-4 border-2 border-dashed">
      <CardHeader className="pb-3 flex items-center justify-between flex-row">
        <CardTitle className="text-lg">📋 Action Items</CardTitle>
        <Button variant="outline" size="sm" onClick={handleExport}>
          {exported ? "✓ Downloaded" : "📥 Export Markdown"}
        </Button>
      </CardHeader>
      <CardContent className="space-y-2">
        {board.action_items.map((item) => (
          <div
            key={item.id}
            className="flex items-center gap-2 rounded-md border bg-background px-3 py-2"
          >
            <span className="flex-1 text-sm">{item.text}</span>
            <Button
              variant="ghost"
              size="icon-xs"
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

        <div className="flex gap-2 pt-2">
          <Input
            value={newAction}
            onChange={(e) => setNewAction(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleAdd()}
            placeholder="Add an action item..."
            className="flex-1"
          />
          <Button variant="outline" onClick={handleAdd}>
            Add
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
