// Generates assets/icon.png (256x256) without any external dependencies.
// Draws a rounded dark square with a white "keyhole" (lock) glyph.
// Run with: npm run icon   (or: node scripts/generate-icon.js)
const zlib = require("node:zlib");
const fs = require("node:fs");
const path = require("node:path");

const SIZE = 256;

// RGBA buffer
const px = Buffer.alloc(SIZE * SIZE * 4, 0);

function set(x, y, r, g, b, a) {
  if (x < 0 || y < 0 || x >= SIZE || y >= SIZE) return;
  const i = (y * SIZE + x) * 4;
  px[i] = r;
  px[i + 1] = g;
  px[i + 2] = b;
  px[i + 3] = a;
}

// Rounded-rect background (deep indigo -> violet vertical gradient)
const radius = 52;
function insideRounded(x, y) {
  const rx = Math.min(x, SIZE - 1 - x);
  const ry = Math.min(y, SIZE - 1 - y);
  if (rx >= radius || ry >= radius) return true;
  const dx = radius - rx;
  const dy = radius - ry;
  return dx * dx + dy * dy <= radius * radius;
}

for (let y = 0; y < SIZE; y++) {
  const t = y / (SIZE - 1);
  const r = Math.round(60 + t * 40); // 60->100
  const g = Math.round(50 + t * 20); // 50->70
  const b = Math.round(140 + t * 80); // 140->220
  for (let x = 0; x < SIZE; x++) {
    if (insideRounded(x, y)) set(x, y, r, g, b, 255);
  }
}

// White keyhole: a circle (top) + trapezoid stem (bottom)
const cx = SIZE / 2;
const headCy = 104;
const headR = 42;
for (let y = 0; y < SIZE; y++) {
  for (let x = 0; x < SIZE; x++) {
    const dx = x - cx;
    const dyHead = y - headCy;
    const inHead = dx * dx + dyHead * dyHead <= headR * headR;
    const stemTop = headCy;
    const stemBot = 188;
    let inStem = false;
    if (y >= stemTop && y <= stemBot) {
      const tt = (y - stemTop) / (stemBot - stemTop);
      const halfW = 14 + tt * 20;
      inStem = Math.abs(dx) <= halfW;
    }
    if (inHead || inStem) set(x, y, 255, 255, 255, 255);
  }
}

// ---- Minimal PNG encoder ----
const CRC_TABLE = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    t[n] = c >>> 0;
  }
  return t;
})();
function crc32(buf) {
  let c = 0xffffffff;
  for (let i = 0; i < buf.length; i++) c = CRC_TABLE[(c ^ buf[i]) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}
function chunk(type, data) {
  const len = Buffer.alloc(4);
  len.writeUInt32BE(data.length, 0);
  const body = Buffer.concat([Buffer.from(type, "ascii"), data]);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(body) >>> 0, 0);
  return Buffer.concat([len, body, crc]);
}

const sig = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
const ihdr = Buffer.alloc(13);
ihdr.writeUInt32BE(SIZE, 0);
ihdr.writeUInt32BE(SIZE, 4);
ihdr[8] = 8; // bit depth
ihdr[9] = 6; // color type RGBA
const raw = Buffer.alloc((SIZE * 4 + 1) * SIZE);
for (let y = 0; y < SIZE; y++) {
  raw[y * (SIZE * 4 + 1)] = 0;
  px.copy(raw, y * (SIZE * 4 + 1) + 1, y * SIZE * 4, (y + 1) * SIZE * 4);
}
const idat = zlib.deflateSync(raw, { level: 9 });
const png = Buffer.concat([
  sig,
  chunk("IHDR", ihdr),
  chunk("IDAT", idat),
  chunk("IEND", Buffer.alloc(0)),
]);

const out = path.join(__dirname, "..", "assets", "icon.png");
fs.writeFileSync(out, png);
console.log("Wrote", out, png.length, "bytes");
