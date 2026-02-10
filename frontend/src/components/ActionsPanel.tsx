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

interface Props {
  send: (type: string, data: Record<string, unknown>) => void;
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
    <Card className="mx-4 mb-4 border-2 border-dashed">
      <CardHeader className="pb-3">
        <CardTitle className="text-lg">📋 Action Items</CardTitle>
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
