import { ComponentFixture, TestBed } from '@angular/core/testing';
import { parseMarkdown } from '../markdown';
import { MarkdownBlocks } from './markdown-blocks';

describe('MarkdownBlocks', () => {
  let component: MarkdownBlocks;
  let fixture: ComponentFixture<MarkdownBlocks>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [MarkdownBlocks],
    }).compileComponents();

    fixture = TestBed.createComponent(MarkdownBlocks);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('blocks', parseMarkdown('# Title\n\nSome **bold** text'));
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
