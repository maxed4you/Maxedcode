import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Ghost } from './ghost';

describe('Ghost', () => {
  let component: Ghost;
  let fixture: ComponentFixture<Ghost>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [Ghost],
    }).compileComponents();

    fixture = TestBed.createComponent(Ghost);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
