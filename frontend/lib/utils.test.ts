import { describe, it, expect } from 'vitest';
import { fmtTime, fmtDuration, stageIndex, stageLabel } from './utils';

describe('fmtTime', () => {
  it('formats under an hour', () => {
    expect(fmtTime(75)).toBe('1:15');
    expect(fmtTime(0)).toBe('0:00');
  });
  it('formats hours', () => {
    expect(fmtTime(3615)).toBe('1:00:15');
  });
});

describe('fmtDuration', () => {
  it('short durations in seconds', () => {
    expect(fmtDuration(35)).toBe('35s');
  });
  it('minutes', () => {
    expect(fmtDuration(600)).toBe('10 min');
  });
  it('hours', () => {
    expect(fmtDuration(10800)).toBe('3.0 h');
  });
});

describe('stage helpers', () => {
  it('stageIndex maps known stages', () => {
    expect(stageIndex('downloading')).toBe(0);
    expect(stageIndex('complete')).toBe(7);
    expect(stageIndex('unknown')).toBe(0);
  });
  it('stageLabel is human readable', () => {
    expect(stageLabel('awaiting_selection')).toBe('Ready to pick clips');
  });
});
