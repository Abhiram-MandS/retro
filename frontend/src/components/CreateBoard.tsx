import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { createBoard } from "@/api/client";
import { setMasterToken, getSessions } from "@/utils/helpers";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

interface RetroTemplate {
  label: string;
  columns: string[];
}

const RETRO_TEMPLATES: RetroTemplate[] = [
  { label: "4Ls — Loved, Learned, Lacked, Longed For", columns: ["Loved", "Learned", "Lacked", "Longed For"] },
  { label: "Mad, Sad, Glad", columns: ["Mad", "Sad", "Glad"] },
  { label: "Start, Stop, Continue", columns: ["Start", "Stop", "Continue"] },
  { label: "Keep, Add, Less, More (KALM)", columns: ["Keep", "Add", "Less", "More"] },
  { label: "Went Well, To Improve, Action Items", columns: ["Went Well", "To Improve", "Action Items"] },
  { label: "Sailboat — Wind, Anchor, Rocks, Island", columns: ["Wind", "Anchor", "Rocks", "Island"] },
  { label: "Starfish — Keep, More, Less, Stop, Start", columns: ["Keep", "More Of", "Less Of", "Stop", "Start"] },
  { label: "Rose, Thorn, Bud", columns: ["Rose", "Thorn", "Bud"] },
  { label: "Lean Coffee — To Discuss, Discussing, Discussed", columns: ["To Discuss", "Discussing", "Discussed"] },
  { label: "DAKI — Drop, Add, Keep, Improve", columns: ["Drop", "Add", "Keep", "Improve"] },
];

const toColumns = (names: string[]) =>
  names.map((name, i) => ({ name, position: i }));

export default function CreateBoard() {
  const navigate = useNavigate();
  const defaultName = (() => {
    const d = new Date();
    const dd = String(d.getDate()).padStart(2, "0");
    const mm = String(d.getMonth() + 1).padStart(2, "0");
    return `${dd}/${mm}/${d.getFullYear()} - Retro`;
  })();
  const [name, setName] = useState(defaultName);
  const [selectedTemplate, setSelectedTemplate] = useState("0");
  const [columns, setColumns] = useState(toColumns(RETRO_TEMPLATES[0].columns));
  const [loading, setLoading] = useState(false);

  const handleTemplateChange = (value: string) => {
    setSelectedTemplate(value);
    const template = RETRO_TEMPLATES[Number(value)];
    setColumns(toColumns(template.columns));
  };

  const addColumn = () => {
    setColumns([...columns, { name: "", position: columns.length }]);
  };

  const removeColumn = (idx: number) => {
    setColumns(
      columns
        .filter((_, i) => i !== idx)
        .map((c, i) => ({ ...c, position: i }))
    );
  };

  const renameColumn = (idx: number, newName: string) => {
    setColumns(columns.map((c, i) => (i === idx ? { ...c, name: newName } : c)));
  };

  const handleCreate = async () => {
    if (!name.trim()) return;
    setLoading(true);
    try {
      const result = await createBoard(
        name,
        columns.filter((c) => c.name.trim())
      );
      setMasterToken(result.board.slug, result.master_token);
      navigate(`/${result.board.slug}`);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  const sessions = getSessions();

  return (
    <div className="min-h-screen bg-background flex items-start justify-center p-4">
      <div className="flex gap-4 items-start w-full max-w-3xl mt-[10vh]">
        <div className="flex-1 min-w-0">
        <Card>
          <CardHeader>
            <CardTitle className="text-2xl">🔄 RetroBoard</CardTitle>
            <CardDescription>
              Create a new retrospective board to get started
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label htmlFor="board-name">Board Name</Label>
              <Input
                id="board-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Sprint 42 Retrospective"
                onKeyDown={(e) => e.key === "Enter" && handleCreate()}
              />
            </div>

            <div className="space-y-2">
              <Label>Template</Label>
              <Select value={selectedTemplate} onValueChange={handleTemplateChange}>
                <SelectTrigger className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {RETRO_TEMPLATES.map((t, i) => (
                    <SelectItem key={i} value={String(i)}>
                      {t.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-3">
              <Label>Columns</Label>
              {columns.map((col, idx) => (
                <div key={idx} className="flex items-center gap-2">
                  <Input
                    value={col.name}
                    onChange={(e) => renameColumn(idx, e.target.value)}
                    placeholder={`Column ${idx + 1}`}
                    className="flex-1"
                  />
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => removeColumn(idx)}
                    className="shrink-0 text-muted-foreground hover:text-destructive"
                  >
                    ✕
                  </Button>
                </div>
              ))}
              <div className="flex items-center gap-2 opacity-50">
                <Input
                  value="📋 Actions"
                  disabled
                  className="flex-1"
                />
                <span className="shrink-0 text-xs text-muted-foreground w-8 text-center">🔒</span>
              </div>
              <p className="text-xs text-muted-foreground">
                The Actions column is always visible and enabled from the Grouping phase.
              </p>
              <Button variant="outline" size="sm" onClick={addColumn}>
                + Add Column
              </Button>
            </div>

            <Button
              className="w-full"
              size="lg"
              onClick={handleCreate}
              disabled={loading || !name.trim()}
            >
              {loading ? "Creating..." : "Create Board"}
            </Button>
          </CardContent>
        </Card>
        </div>

        {sessions.length > 0 && (
          <div className="w-72 shrink-0">
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-base">Recent Boards</CardTitle>
            </CardHeader>
            <CardContent className="space-y-1">
              {sessions.map((s) => (
                <button
                  key={s.slug}
                  onClick={() => navigate(`/${s.slug}`)}
                  className="w-full flex items-center justify-between rounded-md px-3 py-2 text-sm hover:bg-accent transition-colors text-left"
                >
                  <div className="flex items-center gap-2">
                    <span className="font-medium">{s.name}</span>
                    {s.isMaster && (
                      <Badge variant="outline" className="text-[10px] px-1.5 py-0">
                        owner
                      </Badge>
                    )}
                  </div>
                  <span className="text-xs text-muted-foreground">
                    {new Date(s.joinedAt).toLocaleDateString()}
                  </span>
                </button>
              ))}
            </CardContent>
          </Card>
          </div>
        )}
      </div>
    </div>
  );
}
