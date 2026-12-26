/* Adapted from thinking-orbs 0.3.2. Pure local canvas geometry; no React or DOM styles.
MIT License

Copyright (c) 2026 Jakub Antalik

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
*/
function angleDelta(a, b) {
  return Math.atan2(Math.sin(a - b), Math.cos(a - b));
}
function makeProj(yaw, tilt, cx, cy, scale) {
  const st = Math.sin(tilt);
  const ct = Math.cos(tilt);
  const sy = Math.sin(yaw);
  const cyw = Math.cos(yaw);
  return (x, y, z) => {
    const x1 = x * cyw + z * sy;
    const z1 = -x * sy + z * cyw;
    const y1 = y * ct - z1 * st;
    const z2 = y * st + z1 * ct;
    return [cx + x1 * scale, cy - y1 * scale, z2];
  };
}

// Only the 64px breathing and searching presets are used by the console.
const size = 64;
const radiusScale = (size / 300) ** 0.6;

export function paintOrb(ctx, time, busy) {
  const dots = busy ? frameGlobe(time * 2.015) : frameRing(time * 3.24);
  dots.sort((a, b) => a.z - b.z);
  for (const dot of dots) {
    const gray = Math.round((1 - Math.min(1, Math.max(0, dot.white))) * 255);
    ctx.fillStyle = `rgba(${gray},${gray},${gray},${dot.a})`;
    ctx.beginPath();
    ctx.arc(dot.x, dot.y, Math.max(0.3, dot.r), 0, Math.PI * 2);
    ctx.fill();
  }
}

function frameGlobe(t) {
  const spin = 0.5;
  const cx = size / 2;
  const cy = size / 2;
  const radius = (size / 2) * 0.82;
  const tilt = 0.4 + 0.06 * Math.sin(t * 0.35);
  const pt = makeProj(t * spin, tilt, cx, cy, radius);
  const scan = t * (spin + (1.7 - spin) * 4.08);
  const dimBase = 0.45;
  const dots = [];
  const latRings = 11;
  const lonDensity = 29;
  for (let li = 0; li <= latRings; li++) {
    const lat = -Math.PI / 2 + (li / latRings) * Math.PI;
    const cosLat = Math.cos(lat);
    const sinLat = Math.sin(lat);
    const lonCount = Math.max(1, Math.round(Math.abs(cosLat) * lonDensity));
    for (let lj = 0; lj < lonCount; lj++) {
      const lon = (lj / lonCount) * 2 * Math.PI;
      const [px, py, z] = pt(cosLat * Math.cos(lon), sinLat, cosLat * Math.sin(lon));
      const depth = (z + 1) / 2;
      const d = angleDelta(lon + t * spin, scan);
      const boost = Math.exp(-(d * d) / 0.18) * Math.max(0, z);
      dots.push({
        x: px,
        y: py,
        z,
        r: (0.6 * 1.15 + 1.7 * 1.15 * depth + boost) * radiusScale,
        white: 0.62 - 0.54 * depth,
        // dimBase < 1 fades un-scanned dots so the meridian reads clearly
        a: dimBase + (1 - dimBase) * Math.min(1, boost),
      });
    }
  }
  return dots;
}

function frameRing(t) {
  const cx = size / 2;
  const cy = size / 2;
  const R = (size / 2) * 0.78;
  const camTilt = 0.3;
  const pt = makeProj(0, camTilt, cx, cy, 1);
  const dots = [];
  const vy = Math.cos(-camTilt);
  const vz = Math.sin(-camTilt);
  const wobAmp = 0.23 * 0.368;
  const baseR = R / (1 + 0.85 * wobAmp);
  const segs = 44;
  const lanes = 11;
  for (let w = 0; w < lanes; w++) {
    const laneOff = (w - (lanes - 1) / 2) * 0.075;
    const edge = Math.abs(w - (lanes - 1) / 2) / Math.max(1, (lanes - 1) / 2);
    for (let k = 0; k < segs; k++) {
      const a = (k / segs) * 2 * Math.PI;
      const wob =
        (0.16 * Math.sin(a * 3 - t * 1.7 + w * 0.22) + 0.07 * Math.sin(a * 5 + t * 1.1)) * 0.368;
      const x = Math.cos(a);
      const y = vy * Math.sin(a) - vz * laneOff;
      const z = vz * Math.sin(a) + vy * laneOff;
      const l = Math.sqrt(x * x + y * y + z * z);
      const rr = baseR * (1 + wob);
      const [px, py, zr] = pt((x / l) * rr, (y / l) * rr, (z / l) * rr);
      const depth = (zr / R + 1) / 2;
      dots.push({
        x: px,
        y: py,
        z: zr,
        r: (1.1 * 0.956 + 1.7 * 0.956 * depth) * (1 - 0.25 * edge) * radiusScale,
        white: 0.52 - 0.44 * depth + 0.18 * edge,
        a: 0.4 + 0.6 * depth,
      });
    }
  }
  return dots;
}
