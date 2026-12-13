import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, isPdf, openOnServer, runTool } from '../services/api'
import type { ParamValues, ToolInfo } from '../types/api'

/** One image in the history. Frame 0 is always the original upload. */
export interface Frame {
  id: number
  blob: Blob
  url: string
  width: number
  height: number
  label: string
  ms?: number
  /** a file to download instead of the picture, e.g. the PDF made by Image to PDF */
  file?: { blob: Blob; ext: string }
}

/** A PDF the user opened. Tools that read PDFs get this file, whatever picture is on screen. */
export interface OpenPdf {
  file: Blob
  pages: number
}

const MAX_FRAMES = 13            // the original plus 12 edits; older edits are dropped first

type Notify = (kind: 'info' | 'error', text: string) => void

async function readSize(blob: Blob): Promise<{ width: number; height: number }> {
  try {
    const bitmap = await createImageBitmap(blob)
    const size = { width: bitmap.width, height: bitmap.height }
    bitmap.close()
    return size
  } catch {
    throw new Error("This file can't be displayed as an image.")
  }
}

export function useEditor(notify: Notify) {
  const [frames, setFrames] = useState<Frame[]>([])
  const [index, setIndex] = useState(0)
  const [busy, setBusy] = useState<string | null>(null)
  const [pdf, setPdf] = useState<OpenPdf | null>(null)
  const nextId = useRef(1)
  const abort = useRef<AbortController | null>(null)
  const live = useRef<Frame[]>([])
  live.current = frames

  // Release image memory when the page closes.
  useEffect(() => {
    const frames = live
    return () => {
      frames.current.forEach((f) => URL.revokeObjectURL(f.url))
    }
  }, [])

  const makeFrame = (
    blob: Blob, width: number, height: number, label: string, ms?: number, file?: Frame['file'],
  ): Frame => ({
    id: nextId.current++, blob, url: URL.createObjectURL(blob), width, height, label, ms, file,
  })

  const load = useCallback(
    async (blob: Blob) => {
      try {
        let shown = blob
        let size: { width: number; height: number }
        let opened: OpenPdf | null = null
        if (isPdf(blob)) {
          setBusy('Opening PDF…')
          const result = await openOnServer(blob)               // the server draws page 1 for us
          shown = result.blob
          size = { width: result.width, height: result.height }
          opened = { file: blob, pages: result.pages }
        } else {
          size = await readSize(blob)
        }
        abort.current?.abort()
        live.current.forEach((f) => URL.revokeObjectURL(f.url))
        setBusy(null)
        setPdf(opened)
        setFrames([makeFrame(shown, size.width, size.height, opened ? 'Page 1' : 'Original')])
        setIndex(0)
      } catch (error) {
        setBusy(null)
        notify('error', error instanceof ApiError || error instanceof Error ? error.message : 'Could not open this file.')
      }
    },
    [notify],
  )

  const apply = useCallback(
    async (tool: ToolInfo, params: ParamValues) => {
      const source = live.current[index]
      if (!source || busy) return
      const controller = new AbortController()
      abort.current = controller
      setBusy(`Applying ${tool.label}`)
      try {
        // Tools that read PDFs get the opened PDF; every other tool gets the picture on screen.
        const input = tool.accepts === 'pdf' && pdf ? pdf.file : source.blob
        const made = tool.produces !== 'image' ? tool.produces : null
        const [result, file] = await Promise.all([
          runTool(tool.name, input, params, controller.signal),
          made ? runTool(tool.name, input, params, controller.signal, made) : null,   // the PDF to download
        ])
        if (controller.signal.aborted) return
        const frame = makeFrame(
          result.blob, result.width, result.height, tool.label, result.ms,
          file && made ? { blob: file.blob, ext: made } : undefined,
        )

        // Editing from an earlier frame starts a new branch, like undo in any editor.
        const kept = live.current.slice(0, index + 1)
        live.current.slice(index + 1).forEach((f) => URL.revokeObjectURL(f.url))
        let next = [...kept, frame]
        if (next.length > MAX_FRAMES) {
          URL.revokeObjectURL(next[1].url)
          next = [next[0], ...next.slice(2)]
        }
        setFrames(next)
        setIndex(next.length - 1)
        notify('info', `${tool.label} applied`)
      } catch (error) {
        if (controller.signal.aborted) return
        notify('error', error instanceof ApiError ? error.message : 'Something went wrong while applying the tool.')
      } finally {
        if (abort.current === controller) {
          abort.current = null
          setBusy(null)
        }
      }
    },
    [index, busy, pdf, notify],
  )

  const select = useCallback((i: number) => setIndex((cur) => (busy ? cur : Math.max(0, Math.min(i, live.current.length - 1)))), [busy])
  const undo = useCallback(() => setIndex((i) => (busy ? i : Math.max(0, i - 1))), [busy])

  return { frames, index, current: frames[index], busy, pdf, load, apply, select, undo }
}
