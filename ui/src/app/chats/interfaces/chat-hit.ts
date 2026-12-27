/** One chat found by the text it holds (GET /api/search): its id and a piece of text with the words marked. */
export interface ChatHit {
  id: string;
  snippet: string;
}
