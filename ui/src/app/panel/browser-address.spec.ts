import { browserAddress } from './browser-address';

describe('browserAddress', () => {
  const own = 'http://localhost:4200';

  it('adds https to a bare name', () => {
    expect(browserAddress('example.com', own)).toEqual({ url: 'https://example.com/', title: 'example.com' });
  });

  it('keeps http and a port', () => {
    expect(browserAddress('http://localhost:3000/a', own)).toEqual({ url: 'http://localhost:3000/a', title: 'localhost' });
    expect(browserAddress('localhost:3000', own)).toEqual({ url: 'https://localhost:3000/', title: 'localhost' });
  });

  it('refuses what is not a web page', () => {
    expect(browserAddress('  ', own)).toEqual({ error: 'bErrEmpty' });
    expect(browserAddress('file:///c:/x', own)).toEqual({ error: 'bErrProtocol' });
    expect(browserAddress('https://me:pw@example.com', own)).toEqual({ error: 'bErrCredentials' });
    expect(browserAddress('http://localhost:4200/', own)).toEqual({ error: 'bErrSelf' });
  });
});
