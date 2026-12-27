import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ReasoningItem } from './reasoning-item';

describe('ReasoningItem', () => {
  let component: ReasoningItem;
  let fixture: ComponentFixture<ReasoningItem>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ReasoningItem],
    }).compileComponents();

    fixture = TestBed.createComponent(ReasoningItem);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
