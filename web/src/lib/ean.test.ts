import { expect, it } from 'vitest'
import { decodeFrame, decodeRow, validEan } from './ean'

const L = ['0001101', '0011001', '0010011', '0111101', '0100011', '0110001', '0101111', '0111011', '0110111', '0001011']
const flip = (s: string) => [...s].map((b) => (b === '1' ? '0' : '1')).join('')
const mirror = (s: string) => [...s].reverse().join('')
const PARITY = ['LLLLLL', 'LLGLGG', 'LLGGLG', 'LLGGGL', 'LGLLGG', 'LGGLLG', 'LGGGLL', 'LGLGLG', 'LGLGGL', 'LGGLGL']

function modules(code: string): string {
  const d = [...code].map(Number)
  if (code.length === 8) return `101${d.slice(0, 4).map((x) => L[x]).join('')}01010${d.slice(4).map((x) => flip(L[x]!)).join('')}101`
  const left = d.slice(1, 7).map((x, i) => (PARITY[d[0]!]![i] === 'L' ? L[x]! : mirror(flip(L[x]!))))
  return `101${left.join('')}01010${d.slice(7).map((x) => flip(L[x]!)).join('')}101`
}

/** Repeatable noise, so a failure can be reproduced. */
function random(seed: number) {
  return () => {
    seed = (seed * 1103515245 + 12345) % 2147483648
    return seed / 2147483648
  }
}

/** One camera line over a code: `size` pixels per module, blurred, unevenly lit, noisy. */
function photo(code: string, size: number, blur: number, noise: number, next: () => number, width = 640): number[] {
  const bars = modules(code)
  const from = (width - bars.length * size) / 2 + next()
  const ink = Array.from({ length: width * 4 }, (_, i) => (bars[Math.floor((i / 4 - from) / size)] === '1' ? 1 : 0))
  const reach = Math.round(blur * 4)
  return Array.from({ length: width }, (_, x) => {
    let sum = 0
    for (let j = -reach; j <= reach; j++) sum += ink[x * 4 + j] ?? 0
    const light = 150 + 70 * (x / width)
    return light - (sum / (2 * reach + 1)) * light * 0.75 + (next() - 0.5) * noise
  })
}

function codes(count: number, length: 8 | 13, next: () => number): string[] {
  return Array.from({ length: count }, () => {
    const body = Array.from({ length: length - 1 }, () => Math.floor(next() * 10)).join('')
    return body + [...'0123456789'].find((c) => validEan(body + c))
  })
}

it('knows a valid check digit', () => {
  expect(validEan('3017620422003')).toBe(true)
  expect(validEan('3017620422004')).toBe(false)
})

it.each([[13, 2.2, 0.8], [13, 4, 1.5], [8, 3, 1]] as const)('reads EAN-%i at %f px per bar', (length, size, blur) => {
  const next = random(7)
  const wanted = codes(150, length, next)
  const read = wanted.map((code) => decodeRow(photo(code, size, blur, 20, next)))
  expect(read.filter((code, i) => code !== null && code !== wanted[i])).toEqual([])
  expect(read.filter((code) => code !== null).length).toBeGreaterThanOrEqual(143)
})

it('reads a frame held upright, upside down or sideways', () => {
  const row = photo('3017620422003', 3, 1, 8, random(3))
  const frame = (value: (x: number, y: number) => number, width: number, height: number) => ({
    width, height, data: Array.from({ length: width * height * 4 }, (_, i) => value(Math.floor(i / 4) % width, Math.floor(i / 4 / width))),
  })
  expect(decodeFrame(frame((x) => row[x]!, 640, 60))).toBe('3017620422003')
  expect(decodeFrame(frame((x) => row[639 - x]!, 640, 60))).toBe('3017620422003')
  expect(decodeFrame(frame((_, y) => row[y]!, 60, 640))).toBe('3017620422003')
})

it('finds nothing where there is no barcode', () => {
  const next = random(11)
  const lines = Array.from({ length: 400 }, () => {
    let v = 128
    return Array.from({ length: 640 }, () => (v = next() < 0.3 ? next() * 255 : v))
  })
  expect(lines.map(decodeRow).filter(Boolean)).toEqual([])
})
