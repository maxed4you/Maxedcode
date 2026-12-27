import { TestBed } from '@angular/core/testing';
import { Language } from '../../language/language';
import { fakeServer } from '../../server/fake-server';
import { highlight } from './highlight';
import { parseInline, parseMarkdown } from './markdown';
import { MarkdownView } from './markdown-view/markdown-view';

describe('parseMarkdown', () => {
  it('finds headings, paragraphs, rules and quotes', () => {
    expect(parseMarkdown('# Title\n\nOne\ntwo\n\n---\n\n> quoted')).toEqual([
      { kind: 'heading', level: 1, content: [{ kind: 'text', text: 'Title' }] },
      { kind: 'paragraph', lines: [[{ kind: 'text', text: 'One' }], [{ kind: 'text', text: 'two' }]] },
      { kind: 'rule' },
      { kind: 'quote', blocks: [{ kind: 'paragraph', lines: [[{ kind: 'text', text: 'quoted' }]] }] },
    ]);
  });

  it('nests lists, keeps an ordered list\'s first number and marks task boxes', () => {
    const [list] = parseMarkdown('3. a\n4. b\n  - c');
    expect(list).toMatchObject({ kind: 'list', ordered: true, start: 3 });
    expect(list.kind === 'list' && list.entries[1].nested?.entries[0].lines).toEqual([[{ kind: 'text', text: 'c' }]]);
    const [tasks] = parseMarkdown('- [x] done\n- [ ] not');
    expect(tasks.kind === 'list' && tasks.entries.map((entry) => entry.task)).toEqual(['done', 'open']);
  });

  it('reads a table with its alignment and a callout with its kind', () => {
    const [table] = parseMarkdown('| a | b |\n|---|--:|\n| 1 | 2 |');
    expect(table).toMatchObject({ kind: 'table', align: ['', 'right'] });
    const [callout] = parseMarkdown('> [!WARNING]\n> careful');
    expect(callout).toMatchObject({ kind: 'callout', type: 'warning', icon: 'alert', title: [] });
  });

  it('a code block gets its language name, highlighting and, for one command, a way to a terminal', () => {
    const [python] = parseMarkdown('```python\nimport os  # x\n```');
    expect(python).toMatchObject({ kind: 'code', name: 'Python', code: 'import os  # x', oneCommand: false });
    expect(python.kind === 'code' && python.pieces).toEqual([
      { text: 'import', kind: 'k' },
      { text: ' os  ', kind: '' },
      { text: '# x', kind: 'c' },
    ]);
    expect(parseMarkdown('```powershell\nGet-ChildItem\n```')[0]).toMatchObject({ oneCommand: true });
    expect(parseMarkdown('```\nplain\n```')[0]).toMatchObject({ name: '' });
  });
});

describe('parseInline', () => {
  it('marks bold, italic, struck text and code', () => {
    expect(parseInline('**b** *i* ~~s~~ `c`')).toEqual([
      { kind: 'strong', content: [{ kind: 'text', text: 'b' }] },
      { kind: 'text', text: ' ' },
      { kind: 'em', content: [{ kind: 'text', text: 'i' }] },
      { kind: 'text', text: ' ' },
      { kind: 'del', content: [{ kind: 'text', text: 's' }] },
      { kind: 'text', text: ' ' },
      { kind: 'code', text: 'c', isPath: false },
    ]);
  });

  it('links only to http(s) addresses, bare or named', () => {
    expect(parseInline('[site](https://e.com/a_b_c)')).toEqual([
      { kind: 'link', url: 'https://e.com/a_b_c', content: [{ kind: 'text', text: 'site' }] },
    ]);
    expect(parseInline('see https://e.com/x')[1]).toEqual({ kind: 'link', url: 'https://e.com/x', content: [{ kind: 'text', text: 'https://e.com/x' }] });
    expect(parseInline('[x](javascript:alert(1))').some((piece) => piece.kind === 'link')).toBe(false);
  });

  it('keeps Windows paths whole, even with underscores', () => {
    expect(parseInline('see C:\\work\\__init__.py')).toEqual([
      { kind: 'text', text: 'see ' },
      { kind: 'path', path: 'C:\\work\\__init__.py' },
    ]);
    expect(parseInline('`C:\\work\\a.py`')).toEqual([{ kind: 'code', text: 'C:\\work\\a.py', isPath: true }]);
  });

  it('a mark character in the text cannot fake a node', () => {
    expect(parseInline('a\uE0050\uE006b')).toEqual([{ kind: 'text', text: 'a0b' }]);
  });
});

describe('highlight', () => {
  it('a language it does not know is one plain piece', () => {
    expect(highlight('<b>x</b>', 'nope')).toEqual([{ text: '<b>x</b>', kind: '' }]);
  });
});

describe('MarkdownView', () => {
  async function draw(text: string): Promise<HTMLElement> {
    TestBed.configureTestingModule({ providers: [fakeServer({ '/api/texts': { lang: 'en', texts: {}, languages: [] } })] });
    await TestBed.inject(Language).use('en');
    const fixture = TestBed.createComponent(MarkdownView);
    fixture.componentRef.setInput('text', text);
    await fixture.whenStable();
    return fixture.nativeElement as HTMLElement;
  }

  it('draws the tree with the templates', async () => {
    const page = await draw('# Hi\n\n- **a**\n\n```js\nlet x\n```');
    expect(page.querySelector('h1')?.textContent?.trim()).toBe('Hi');
    expect(page.querySelector('li strong')?.textContent?.trim()).toBe('a');
    expect(page.querySelector('.codeblock .tk')?.textContent).toBe('let');
  });

  it('never lets the text become markup', async () => {
    const page = await draw('<img src=x onerror=alert(1)> **<script>x</script>**\n\n| <b>a</b> |\n|---|\n\n[x](javascript:alert(1))');
    expect(page.querySelector('img, script, b')).toBeNull();
    expect(page.querySelector('a[href^="javascript"]')).toBeNull();
    expect(page.textContent).toContain('<img src=x onerror=alert(1)>');
  });
});
