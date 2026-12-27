/** What went wrong, as the server said it ({"error": "..."}) or as the request failed. */
export function errorText(error: unknown): string {
  const message = error instanceof Error ? error.message : String(error);
  try {
    const answer = JSON.parse(message) as { error?: unknown };
    if (answer && typeof answer.error === 'string') return answer.error;
  } catch {
    // not JSON: the message itself
  }
  return message;
}
