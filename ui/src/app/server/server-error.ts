/** An answer of the maxedcode server that is not 2xx: its status and its {"error": ...} text. */
export class ServerError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}
