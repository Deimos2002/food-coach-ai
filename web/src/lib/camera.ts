import { decodeFrame } from './ean'

interface NativeDetector { detect(source: HTMLVideoElement): Promise<{ rawValue: string }[]> }
interface NativeDetectorClass {
  new (options: { formats: string[] }): NativeDetector
  getSupportedFormats(): Promise<string[]>
}

type Reader = (video: HTMLVideoElement) => Promise<string | null>

/** The browser's own reader when it has one (Android), else ours (iPhone, computers). */
async function reader(): Promise<Reader> {
  const Native = (globalThis as { BarcodeDetector?: NativeDetectorClass }).BarcodeDetector
  if (Native && (await Native.getSupportedFormats()).includes('ean_13')) {
    const detector = new Native({ formats: ['ean_13', 'ean_8', 'upc_a'] })
    return async (video) => (await detector.detect(video))[0]?.rawValue ?? null
  }
  const canvas = document.createElement('canvas')
  const context = canvas.getContext('2d', { willReadFrequently: true })
  return async (video) => {
    if (!context || !video.videoWidth) return null
    const scale = Math.min(1, 960 / Math.max(video.videoWidth, video.videoHeight))
    canvas.width = Math.round(video.videoWidth * scale)
    canvas.height = Math.round(video.videoHeight * scale)
    context.drawImage(video, 0, 0, canvas.width, canvas.height)
    return decodeFrame(context.getImageData(0, 0, canvas.width, canvas.height))
  }
}

/**
 * Shows the rear camera in `video` and calls `onCode` once, when two looks in a row agree.
 * The pictures stay on the device. Returns the function that turns the camera off.
 */
export function watchBarcodes(video: HTMLVideoElement, onCode: (code: string) => void, onError: (error: unknown) => void): () => void {
  let stopped = false
  let stream: MediaStream | undefined
  let timer: ReturnType<typeof setTimeout> | undefined
  const stop = () => {
    stopped = true
    clearTimeout(timer)
    stream?.getTracks().forEach((track) => track.stop())
  }
  const start = async () => {
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment', width: { ideal: 1280 } } })
    if (stopped) return stop()
    video.srcObject = stream
    await video.play()
    const read = await reader()
    let last: string | null = null
    const look = async () => {
      const code = await read(video).catch(() => null)
      if (stopped) return
      if (code && code === last) {
        stop()
        onCode(code)
        return
      }
      last = code ?? last
      timer = setTimeout(() => void look(), 120)
    }
    await look()
  }
  start().catch((error: unknown) => {
    if (!stopped) onError(error)
    stop()
  })
  return stop
}
