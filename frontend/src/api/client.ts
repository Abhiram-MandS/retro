const API_URL = import.meta.env.VITE_API_URL || "";

export async function createBoard(
  name: string,
  columns: { name: string; position: number }[]
): Promise<{ board: import("../types").BoardData; master_token: string }> {
  const res = await fetch(`${API_URL}/api/boards`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, columns }),
  });
  if (!res.ok) throw new Error("Failed to create board");
  return res.json();
}

export async function getBoard(
  slug: string
): Promise<import("../types").BoardData> {
  const res = await fetch(`${API_URL}/api/boards/${slug}`);
  if (!res.ok) throw new Error("Board not found");
  return res.json();
}
