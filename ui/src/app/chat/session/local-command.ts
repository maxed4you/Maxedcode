import { LOCAL_COMMANDS } from './constants/local-commands';

/** The message is one of maxedcode's own commands (/compact, /context ...): it is not one of the chat's turns. */
export function isLocalCommand(text: string): boolean {
  const found = String(text ?? '').trim().match(/^\/(\w+)(\s|$)/);
  return !!found && LOCAL_COMMANDS.includes(found[1].toLowerCase());
}
