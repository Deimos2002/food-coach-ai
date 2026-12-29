// Reads EAN-13, EAN-8 and UPC-A barcodes from pixels, for browsers without BarcodeDetector (iPhone).
// shortcut: straight lines through the frame only, needs a sharp and fairly flat code; use zxing-wasm if real scans fail often

/** Bar widths of each digit, in modules. Right-hand digits use the same widths. */
const WIDTHS = ['3211', '2221', '2122', '1411', '1132', '1231', '1114', '1312', '1213', '3112'].map((s) => [...s].map(Number))
/** Which of the six left digits are mirrored (G); this encodes the first digit of an EAN-13. */
const PARITY = ['LLLLLL', 'LLGLGG', 'LLGGLG', 'LLGGGL', 'LGLLGG', 'LGGLLG', 'LGGGLL', 'LGLGLG', 'LGLGGL', 'LGGLGL']

export function validEan(code: string): boolean {
  const digits = [...code].map(Number).reverse()
  return digits.reduce((sum, d, i) => sum + d * (i % 2 ? 3 : 1), 0) % 10 === 0
}

/** Bar edges to a fraction of a pixel, against the local mid-grey. Returns run lengths from the first dark run. */
function runLengths(row: ArrayLike<number>): { runs: number[]; quiet: number } {
  const radius = Math.max(8, Math.round(row.length * 0.04))
  const edges: number[] = []
  let dark = false
  let previous = 0
  for (let i = 0; i < row.length; i++) {
    let low = 255
    let high = 0
    for (let j = Math.max(0, i - radius); j <= Math.min(row.length - 1, i + radius); j++) {
      const v = row[j]!
      if (v < low) low = v
      if (v > high) high = v
    }
    // Below or above mid-grey; a flat area is background.
    const d = high - low < 24 ? 1 : row[i]! - (low + high) / 2
    if (d < 0 !== dark) {
      dark = !dark
      edges.push(i - 1 + Math.abs(previous) / (Math.abs(previous) + Math.abs(d) || 1))
    }
    previous = d
  }
  return { runs: edges.slice(1).map((e, i) => e - edges[i]!), quiet: edges[0] ?? 0 }
}

function readDigit(runs: number[], at: number, mirrored: boolean): [digit: number, mirrored: boolean] | null {
  const four = runs.slice(at, at + 4)
  const sum = four.reduce((a, b) => a + b, 0)
  let best: [number, boolean] | null = null
  let least = 1.1 // modules of total error; two digits differ by at least 2
  for (const flip of mirrored ? [false, true] : [false]) {
    WIDTHS.forEach((widths, digit) => {
      const error = four.reduce((e, run, i) => e + Math.abs(run * 7 / sum - widths[flip ? 3 - i : i]!), 0)
      if (error < least) {
        least = error
        best = [digit, flip]
      }
    })
  }
  return best
}

/** `half` digits on each side: 6 for EAN-13, 4 for EAN-8. */
function readCode(raw: number[], half: 4 | 6): string | null {
  const middle = 3 + half * 4
  const module = raw.reduce((a, b) => a + b, 0) / (11 + half * 14)
  const guards = [0, 1, 2, middle, middle + 1, middle + 2, middle + 3, middle + 4, raw.length - 3, raw.length - 2, raw.length - 1]
  if (guards.some((i) => raw[i]! < module * 0.4 || raw[i]! > module * 1.8)) return null
  // Blur and exposure make every bar a little wider or narrower; the guards say by how much.
  const mean = (dark: boolean) => {
    const some = guards.filter((i) => (i % 2 === 0) === dark).map((i) => raw[i]!)
    return some.reduce((a, b) => a + b, 0) / some.length
  }
  const growth = (mean(true) - mean(false)) / 2
  const runs = raw.map((run, i) => run + (i % 2 ? growth : -growth))
  let code = ''
  let parity = ''
  for (let i = 0; i < half * 2; i++) {
    const left = i < half
    const read = readDigit(runs, 3 + i * 4 + (left ? 0 : 5), left && half === 6)
    if (!read) return null
    code += read[0]
    if (left) parity += read[1] ? 'G' : 'L'
  }
  if (half === 6) {
    const first = PARITY.indexOf(parity)
    if (first < 0) return null
    code = first + code
  }
  return validEan(code) ? code : null
}

/** The barcode crossed by one line of grey values, in either direction, or null. */
export function decodeRow(row: ArrayLike<number>): string | null {
  const { runs, quiet } = runLengths(row)
  for (const half of [6, 4] as const) {
    const count = 11 + half * 8
    for (let start = 0; start + count <= runs.length; start += 2) {
      const some = runs.slice(start, start + count)
      const module = some.reduce((a, b) => a + b, 0) / (11 + half * 14)
      if ((start ? runs[start - 1]! : quiet) < module * 4) continue
      const code = readCode(some, half) ?? readCode(some.reverse(), half)
      if (code) return code
    }
  }
  return null
}

/** Tries lines across and down the frame, starting from the middle. */
export function decodeFrame({ data, width, height }: { data: ArrayLike<number>; width: number; height: number }): string | null {
  const grey = (x: number, y: number) => {
    const i = (y * width + x) * 4
    return data[i]! * 0.3 + data[i + 1]! * 0.59 + data[i + 2]! * 0.11
  }
  for (const at of [0.5, 0.42, 0.58, 0.34, 0.66, 0.26, 0.74]) {
    const y = Math.round(height * at)
    const x = Math.round(width * at)
    // Three neighbouring lines averaged: less camera noise.
    const code = decodeRow(Array.from({ length: width }, (_, i) => (grey(i, y - 1) + grey(i, y) + grey(i, y + 1)) / 3))
      ?? decodeRow(Array.from({ length: height }, (_, i) => (grey(x - 1, i) + grey(x, i) + grey(x + 1, i)) / 3))
    if (code) return code
  }
  return null
}
