import { errorText } from './error-text';
import { ServerError } from './server-error';

describe('errorText', () => {
  it('reads the error the server answered', () => {
    expect(errorText(new ServerError(400, '{"error": "bad name"}'))).toBe('bad name');
  });

  it('keeps any other message', () => {
    expect(errorText(new Error('Failed to fetch'))).toBe('Failed to fetch');
    expect(errorText('gone')).toBe('gone');
  });
});
