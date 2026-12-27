import { TokenUsage } from '../../answer/interfaces/token-usage';
import { TurnTiming } from './turn-timing';

/** The status line under the input: the chat's turns and steps, the last request's tokens, the speed. */
export interface TurnStats {
  turns: number;
  steps: number;
  usage?: TokenUsage | null;
  timing?: TurnTiming | null;
}
