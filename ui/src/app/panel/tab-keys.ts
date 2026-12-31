/** Keys that move between the panel's tabs or close one (App.shortcut): a terminal leaves them to the window. */
export function isTabKey(event: Pick<KeyboardEvent, 'code' | 'ctrlKey' | 'altKey'>): boolean {
  return event.ctrlKey && (event.altKey ? event.code === 'KeyW' : event.code === 'Tab');
}
