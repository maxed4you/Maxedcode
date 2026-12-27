import { ComponentFixture, TestBed } from '@angular/core/testing';
import { McpSection } from './mcp-section';

describe('McpSection', () => {
  let component: McpSection;
  let fixture: ComponentFixture<McpSection>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [McpSection],
    }).compileComponents();

    fixture = TestBed.createComponent(McpSection);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
