import { describe, expect, it } from "vitest";

import { gridCellsToBbox, normalizeRect } from "./bbox";

describe("normalizeRect", () => {
  it("normalizes drag rectangles against displayed screenshot bounds", () => {
    expect(normalizeRect({ x: 50, y: 25, width: 100, height: 50 }, { width: 200, height: 100 })).toEqual({
      x: 0.25,
      y: 0.25,
      width: 0.5,
      height: 0.5,
    });
  });

  it("handles reverse drags and clamps to the screenshot", () => {
    expect(normalizeRect({ x: 220, y: 110, width: -120, height: -70 }, { width: 200, height: 100 })).toEqual({
      x: 0.5,
      y: 0.4,
      width: 0.5,
      height: 0.6,
    });
  });
});

describe("gridCellsToBbox", () => {
  it("converts one 16-grid cell into a normalized quarter by default", () => {
    expect(gridCellsToBbox([2])).toEqual({
      x: 0.5,
      y: 0,
      width: 0.25,
      height: 0.25,
    });
  });

  it("wraps a selected 16-grid column with one compatible bbox", () => {
    expect(gridCellsToBbox([2, 6, 10, 14])).toEqual({
      x: 0.5,
      y: 0,
      width: 0.25,
      height: 1,
    });
  });

  it("wraps a selected 16-grid row with one compatible bbox", () => {
    expect(gridCellsToBbox([4, 5, 6, 7])).toEqual({
      x: 0,
      y: 0.25,
      width: 1,
      height: 0.25,
    });
  });

  it("supports all selected 16-grid cells", () => {
    expect(gridCellsToBbox(Array.from({ length: 16 }, (_, index) => index))).toEqual({
      x: 0,
      y: 0,
      width: 1,
      height: 1,
    });
  });

  it("ignores invalid and duplicate cells", () => {
    expect(gridCellsToBbox([-1, 0, 0, 16])).toEqual({
      x: 0,
      y: 0,
      width: 0.25,
      height: 0.25,
    });
  });

  it("keeps explicit 3x3 calls compatible", () => {
    expect(gridCellsToBbox([2], 3, 3)).toEqual({
      x: 0.6667,
      y: 0,
      width: 0.3333,
      height: 0.3333,
    });
  });
});
