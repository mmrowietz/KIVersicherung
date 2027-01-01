// Kleiner QR-Code nach ISO/IEC 18004: Bytes, Fehlerstufe L, Version 5 oder 6. Damit verlässt das Geheimnis der Authenticator-App die Seite nicht.
const VERSIONS = [{ version: 5, data: 108, blocks: 1, check: 26 }, { version: 6, data: 136, blocks: 2, check: 18 }];
const EXP = [], LOG = [];
for (let i = 0, value = 1; i < 255; i += 1) {
  EXP[i] = value; LOG[value] = i;
  value = value << 1 ^ (value & 128 ? 0x11d : 0);
}
const multiply = (a, b) => (a && b ? EXP[(LOG[a] + LOG[b]) % 255] : 0);

/** Reed-Solomon-Prüfbytes eines Blocks. */
function checkBytes(data, count) {
  let generator = [1];
  for (let i = 0; i < count; i += 1) {
    generator = [...generator, 0].map((value, index) => value ^ (index ? multiply(generator[index - 1], EXP[i]) : 0));
  }
  const rest = [...data, ...Array(count).fill(0)];
  for (let i = 0; i < data.length; i += 1) {
    const factor = rest[i];
    generator.forEach((value, index) => { rest[i + index] ^= multiply(value, factor); });
  }
  return rest.slice(data.length);
}

function codewords(bytes, spec) {
  const bits = [0, 1, 0, 0];
  const push = (value, length) => { for (let i = length - 1; i >= 0; i -= 1) bits.push(value >> i & 1); };
  push(bytes.length, 8);
  bytes.forEach((byte) => push(byte, 8));
  push(0, 4);
  while (bits.length % 8) bits.push(0);
  const data = [];
  for (let i = 0; i < bits.length; i += 8) data.push(parseInt(bits.slice(i, i + 8).join(''), 2));
  for (let pad = 0xec; data.length < spec.data; pad ^= 0xec ^ 0x11) data.push(pad);
  const size = spec.data / spec.blocks;
  const blocks = Array.from({ length: spec.blocks }, (_, i) => data.slice(i * size, (i + 1) * size));
  const checks = blocks.map((block) => checkBytes(block, spec.check));
  const interleave = (rows) => rows[0].flatMap((_, i) => rows.map((row) => row[i]));
  return [...interleave(blocks), ...interleave(checks)];
}

const MASKS = [(r, c) => (r + c) % 2, (r) => r % 2, (r, c) => c % 3, (r, c) => (r + c) % 3, (r, c) => (Math.floor(r / 2) + Math.floor(c / 3)) % 2,
  (r, c) => r * c % 2 + r * c % 3, (r, c) => (r * c % 2 + r * c % 3) % 2, (r, c) => ((r + c) % 2 + r * c % 3) % 2];

function formatBits(mask) {
  const data = 1 << 3 | mask; // 01 steht für Fehlerstufe L
  let rest = data << 10;
  for (let i = 14; i >= 10; i -= 1) if (rest >> i & 1) rest ^= 0x537 << i - 10;
  return (data << 10 | rest) ^ 0x5412;
}

/** Zeilen aus 0 und 1 oder ``null``, wenn der Text nicht passt. */
export function qrMatrix(text, mask = 0) {
  const bytes = [...new TextEncoder().encode(text)];
  const spec = VERSIONS.find((item) => bytes.length <= item.data - 2);
  if (!spec) return null;
  const size = 17 + 4 * spec.version;
  const grid = Array.from({ length: size }, () => Array(size).fill(null));
  const square = (row, column, radius, dark) => {
    for (let r = -radius; r <= radius; r += 1) for (let c = -radius; c <= radius; c += 1) {
      if (grid[row + r]?.[column + c] !== undefined) grid[row + r][column + c] = dark(Math.max(Math.abs(r), Math.abs(c)));
    }
  };
  [[3, 3], [3, size - 4], [size - 4, 3]].forEach(([r, c]) => square(r, c, 4, (distance) => Number(distance !== 2 && distance !== 4)));
  square(size - 7, size - 7, 2, (distance) => Number(distance !== 1));
  for (let i = 8; i < size - 8; i += 1) grid[6][i] = grid[i][6] = Number(i % 2 === 0);
  const format = formatBits(mask), bit = (i) => format >> i & 1;
  for (let i = 0; i < 15; i += 1) {
    const row = i < 6 ? i : i < 8 ? i + 1 : size - 15 + i;
    const column = i < 8 ? size - 1 - i : i === 8 ? 7 : 14 - i;
    grid[row][8] = bit(i);
    grid[8][column] = bit(i);
  }
  grid[size - 8][8] = 1;
  const stream = codewords(bytes, spec).flatMap((byte) => [7, 6, 5, 4, 3, 2, 1, 0].map((i) => byte >> i & 1));
  let next = 0, upwards = true;
  for (let right = size - 1; right > 0; right -= 2, upwards = !upwards) {
    if (right === 6) right = 5;
    for (let step = 0; step < size; step += 1) {
      const row = upwards ? size - 1 - step : step;
      for (const column of [right, right - 1]) {
        if (grid[row][column] === null) grid[row][column] = (stream[next++] || 0) ^ Number(MASKS[mask](row, column) === 0);
      }
    }
  }
  return grid;
}

/** SVG mit vier Punkten Rand, immer dunkel auf hell, damit Kameras es lesen. */
export function qrSvg(text) {
  const grid = qrMatrix(text);
  if (!grid) return '';
  const size = grid.length + 8;
  const path = grid.flatMap((row, r) => row.map((dark, c) => (dark ? `M${c + 4} ${r + 4}h1v1h-1z` : ''))).join('');
  return `<svg viewBox="0 0 ${size} ${size}" style="width:220px;height:220px" role="img" aria-label="QR-Code für die Authenticator-App" shape-rendering="crispEdges">` +
    `<rect width="${size}" height="${size}" fill="#fff"/><path d="${path}" fill="#000"/></svg>`;
}
