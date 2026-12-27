/** A command the window understands, typed after "/". */
export interface WindowCommand {
  name: string;
  /** The texts.csv key of what it does. */
  textKey: string;
  /** A button does the same: offered only once its first letters are typed, not in the list a bare "/" opens. */
  onlyWhenTyped?: boolean;
}
