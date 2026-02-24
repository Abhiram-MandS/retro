import { useMemo, useState } from "react";
import { useBoardStore } from "@/store/boardStore";
import { getMasterToken } from "@/utils/helpers";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { Badge } from "@/components/ui/badge";
import type { Phase } from "@/types";

interface Props {
  send: (type: string, data: Record<string, unknown>) => void;
  slug: string;
}

export default function PhaseControls({ send, slug }: Props) {
  const board = useBoardStore((s) => s.board);
  const timerRemaining = useBoardStore((s) => s.timerRemaining);
  const timerActive = useBoardStore((s) => s.timerActive);
  const timerHasStarted = useBoardStore((s) => s.timerHasStarted);
  const masterToken = useMemo(() => getMasterToken(slug), [slug]);
  const isMaster = !!masterToken;

  const [timerInput, setTimerInput] = useState(5);
  const [votingTimerInput, setVotingTimerInput] = useState(1);
  const [votesPerUser, setVotesPerUser] = useState(5);
  const [allowMultiVote, setAllowMultiVote] = useState(false);
  const [allowSelfVote, setAllowSelfVote] = useState(true);

  if (!board) return null;

  const formatTime = (s: number) =>
    `${Math.floor(s / 60)}:${(s % 60).toString().padStart(2, "0")}`;

  const phaseLabel = board.phase === "WRITING" && !timerHasStarted ? "WAITING" : board.phase;

  // Non-master users: show phase + timer + emoji reactions
  if (!isMaster) {
    return (
      <div className="bg-muted border-b px-4 py-3 flex items-center gap-3 text-sm">
        <Badge variant="outline" className="text-xs font-semibold">
          Phase: {phaseLabel}
        </Badge>
        {timerRemaining !== null && (board.phase === "WRITING" || board.phase === "VOTING") && (
          <Badge variant={timerRemaining < 30 ? "destructive" : "default"} className="text-base font-mono px-3 py-1">
            ⏱ {formatTime(timerRemaining)}
          </Badge>
        )}
        {board.phase === "ACTIONS" && (
          <div className="flex items-center gap-1.5">
            {[
              { emoji: "👍", label: "Thumbs Up" },
              { emoji: "😂", label: "Laugh" },
              { emoji: "👏", label: "Clap" },
              { emoji: "🎉", label: "Tada" },
              { emoji: "❤️", label: "Love" },
            ].map(({ emoji, label }) => (
              <Button
                key={label}
                variant="outline"
                size="sm"
                className="text-base px-2.5 h-8"
                title={label}
                onClick={() => send("reaction", { emoji })}
              >
                {emoji}
              </Button>
            ))}
          </div>
        )}
      </div>
    );
  }

  const changePhase = (phase: Phase, votingConfig?: Record<string, unknown>) => {
    send("change_phase", {
      phase,
      master_token: masterToken,
      ...(votingConfig ? { voting_config: votingConfig } : {}),
    });
  };

  const startTimer = () => {
    send("start_timer", { seconds: timerInput * 60, master_token: masterToken });
  };

  const stopTimer = () => {
    send("stop_timer", { master_token: masterToken });
  };

  return (
    <div className="bg-muted border-b px-4 py-3 flex items-center gap-3 flex-wrap text-sm">
      <Badge variant="outline" className="text-xs font-semibold">
        Phase: {phaseLabel}
      </Badge>

      {timerRemaining !== null && (board.phase === "WRITING" || board.phase === "VOTING") && (
        <Badge variant={timerRemaining < 30 ? "destructive" : "default"} className="text-base font-mono px-3 py-1">
          ⏱ {formatTime(timerRemaining)}
        </Badge>
      )}

      {board.phase === "WRITING" && (
        <>
          {!timerActive ? (
            <>
              <div className="flex items-center gap-1.5">
                <Input
                  type="number"
                  value={timerInput}
                  onChange={(e) => setTimerInput(Number(e.target.value))}
                  className="w-20 h-8"
                  min={1}
                />
                <span className="text-muted-foreground text-xs">min</span>
              </div>
              <div className="flex items-center gap-1.5">
                <Checkbox
                  id="hide-authors"
                  checked={board.hide_authors}
                  onCheckedChange={(v) =>
                    send("update_hide_authors", { hide_authors: !!v, master_token: masterToken })
                  }
                />
                <Label htmlFor="hide-authors" className="text-xs">Hide authors</Label>
              </div>
            </>
          ) : null}
          {!timerActive ? (
            <Button variant="outline" size="sm" onClick={startTimer}>
              ▶ {timerHasStarted ? "Continue Writing" : "Start Writing"}
            </Button>
          ) : (
            <Button variant="outline" size="sm" className="px-2.5" onClick={stopTimer}>
              ■
            </Button>
          )}
          {timerHasStarted && (
            <Button size="sm" onClick={() => changePhase("GROUPING")}>
              → Start Grouping
            </Button>
          )}
        </>
      )}

      {board.phase === "GROUPING" && (
        <>
          <div className="flex items-center gap-3 flex-wrap">
            <div className="flex items-center gap-1.5">
              <Label htmlFor="votes-per-user" className="text-xs whitespace-nowrap">
                Votes/user:
              </Label>
              <Input
                id="votes-per-user"
                type="number"
                value={votesPerUser}
                onChange={(e) => setVotesPerUser(Number(e.target.value))}
                className="w-16 h-8"
                min={1}
              />
            </div>
            <div className="flex items-center gap-1.5">
              <Label htmlFor="voting-timer" className="text-xs whitespace-nowrap">
                Timer:
              </Label>
              <Input
                id="voting-timer"
                type="number"
                value={votingTimerInput}
                onChange={(e) => setVotingTimerInput(Number(e.target.value))}
                className="w-20 h-8"
                min={1}
              />
              <span className="text-muted-foreground text-xs">min</span>
            </div>
            <div className="flex items-center gap-1.5">
              <Checkbox
                id="multi-vote"
                checked={allowMultiVote}
                onCheckedChange={(v) => setAllowMultiVote(!!v)}
              />
              <Label htmlFor="multi-vote" className="text-xs">Multi-vote</Label>
            </div>
            <div className="flex items-center gap-1.5">
              <Checkbox
                id="self-vote"
                checked={allowSelfVote}
                onCheckedChange={(v) => setAllowSelfVote(!!v)}
              />
              <Label htmlFor="self-vote" className="text-xs">Self-vote</Label>
            </div>
          </div>
          <Button
            size="sm"
            onClick={() => {
              changePhase("VOTING", {
                votes_per_user: votesPerUser,
                allow_multi_vote: allowMultiVote,
                allow_self_vote: allowSelfVote,
              });
              setTimeout(() => {
                send("start_timer", { seconds: votingTimerInput * 60, master_token: masterToken });
              }, 100);
            }}
          >
            → Start Voting
          </Button>
          <Button variant="ghost" size="sm" onClick={() => changePhase("ACTIONS")}>
            Skip to Actions →
          </Button>
        </>
      )}

      {board.phase === "VOTING" && (
        <>
          <Button size="sm" onClick={() => changePhase("ACTIONS")}>
            → Finish Voting
          </Button>
        </>
      )}

      {board.phase === "ACTIONS" && (
        <div className="flex items-center gap-1.5">
          {[
            { emoji: "👍", label: "Thumbs Up" },
              { emoji: "😂", label: "Laugh" },
            { emoji: "👏", label: "Clap" },
            { emoji: "🎉", label: "Tada" },
            { emoji: "❤️", label: "Love" },
          ].map(({ emoji, label }) => (
            <Button
              key={label}
              variant="outline"
              size="sm"
              className="text-base px-2.5 h-8"
              title={label}
              onClick={() => send("reaction", { emoji })}
            >
              {emoji}
            </Button>
          ))}
        </div>
      )}

      {(board.phase === "GROUPING" || board.phase === "VOTING" || board.phase === "ACTIONS") && (
        <Button
          variant="outline"
          size="sm"
          className="ml-auto"
          onClick={() =>
            send("update_hide_authors", { hide_authors: !board.hide_authors, master_token: masterToken })
          }
        >
          {board.hide_authors ? "👤 Show Authors" : "👤 Hide Authors"}
        </Button>
      )}
    </div>
  );
}
