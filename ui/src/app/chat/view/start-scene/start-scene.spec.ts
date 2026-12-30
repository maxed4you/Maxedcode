import { ComponentFixture, TestBed } from '@angular/core/testing';
import { StartScene } from './start-scene';

describe('StartScene', () => {
  let component: StartScene;
  let fixture: ComponentFixture<StartScene>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [StartScene],
    }).compileComponents();

    fixture = TestBed.createComponent(StartScene);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
