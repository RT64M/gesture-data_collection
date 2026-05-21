export type NormalizedBbox = {
  x: number;
  y: number;
  width: number;
  height: number;
};

export function normalizeRect(rect: { x: number; y: number; width: number; height: number }, bounds: { width: number; height: number }): NormalizedBbox {
  const left = clamp(Math.min(rect.x, rect.x + rect.width), 0, bounds.width);
  const right = clamp(Math.max(rect.x, rect.x + rect.width), 0, bounds.width);
  const top = clamp(Math.min(rect.y, rect.y + rect.height), 0, bounds.height);
  const bottom = clamp(Math.max(rect.y, rect.y + rect.height), 0, bounds.height);
  return {
    x: roundUnit(left / Math.max(1, bounds.width)),
    y: roundUnit(top / Math.max(1, bounds.height)),
    width: roundUnit((right - left) / Math.max(1, bounds.width)),
    height: roundUnit((bottom - top) / Math.max(1, bounds.height)),
  };
}

export function isUsableBbox(value: NormalizedBbox | null | undefined): value is NormalizedBbox {
  return Boolean(value && value.width > 0 && value.height > 0);
}

export function gridCellsToBbox(cells: number[], columns = 4, rows = 4): NormalizedBbox | null {
  const maxCells = columns * rows;
  const validCells = Array.from(
    new Set(cells.filter((cell) => Number.isInteger(cell) && cell >= 0 && cell < maxCells)),
  );
  if (!validCells.length) return null;

  const columnsSelected = validCells.map((cell) => cell % columns);
  const rowsSelected = validCells.map((cell) => Math.floor(cell / columns));
  const minColumn = Math.min(...columnsSelected);
  const maxColumn = Math.max(...columnsSelected);
  const minRow = Math.min(...rowsSelected);
  const maxRow = Math.max(...rowsSelected);

  return {
    x: roundUnit(minColumn / columns),
    y: roundUnit(minRow / rows),
    width: roundUnit((maxColumn - minColumn + 1) / columns),
    height: roundUnit((maxRow - minRow + 1) / rows),
  };
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

function roundUnit(value: number): number {
  return Math.round(value * 10000) / 10000;
}
