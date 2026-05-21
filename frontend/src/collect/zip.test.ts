import { describe, expect, it } from "vitest";
import { unzipSync } from "node:zlib";

import { buildStoredZipBytes } from "./zip";

describe("buildStoredZip", () => {
  it("writes files that can be read from the central directory", async () => {
    const bytes = await buildStoredZipBytes([
      { path: "collection_package.json", data: "{\"ok\":true}" },
      { path: "media/videos/record.webm", data: new Uint8Array([1, 2, 3]) },
    ]);
    const files = readStoredZip(bytes);
    expect(new TextDecoder().decode(files.get("collection_package.json"))).toBe("{\"ok\":true}");
    expect(Array.from(files.get("media/videos/record.webm") || [])).toEqual([1, 2, 3]);
  });
});

function readStoredZip(bytes: Uint8Array): Map<string, Uint8Array> {
  const files = new Map<string, Uint8Array>();
  let offset = 0;
  while (readU32(bytes, offset) === 0x04034b50) {
    const compression = readU16(bytes, offset + 8);
    const compressedSize = readU32(bytes, offset + 18);
    const fileSize = readU32(bytes, offset + 22);
    const nameLength = readU16(bytes, offset + 26);
    const extraLength = readU16(bytes, offset + 28);
    const nameStart = offset + 30;
    const dataStart = nameStart + nameLength + extraLength;
    const data = bytes.slice(dataStart, dataStart + compressedSize);
    const name = new TextDecoder().decode(bytes.slice(nameStart, nameStart + nameLength));
    files.set(name, compression === 0 ? data : unzipSync(data).subarray(0, fileSize));
    offset = dataStart + compressedSize;
  }
  return files;
}

function readU16(bytes: Uint8Array, offset: number): number {
  return new DataView(bytes.buffer, bytes.byteOffset + offset, 2).getUint16(0, true);
}

function readU32(bytes: Uint8Array, offset: number): number {
  return new DataView(bytes.buffer, bytes.byteOffset + offset, 4).getUint32(0, true);
}
