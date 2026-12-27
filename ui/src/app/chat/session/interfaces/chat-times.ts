/** How long a chat's turns, model steps and tools took, and its helpers' timelines (GET /api/session, "times"). */
export interface ChatTimes {
  /** turn number -> its time and each model step's time. */
  turns?: Record<string, { ms?: number; model?: number[] }>;
  /** tool call id -> its time. */
  tools?: Record<string, number>;
  /** helper call id -> its reasoning per step: [step, text]. */
  think?: Record<string, [number, string][]>;
  /** helper call id -> what it did, line by line. */
  acts?: Record<string, string[]>;
}
