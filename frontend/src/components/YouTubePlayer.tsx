import { useEffect, useImperativeHandle, useRef, type Ref } from 'react'

// Minimal typing for the parts of the YouTube IFrame API we use.
interface YTPlayer {
  seekTo(seconds: number, allowSeekAhead: boolean): void
  playVideo(): void
  destroy(): void
}

interface YTNamespace {
  Player: new (
    element: HTMLElement,
    options: {
      videoId: string
      playerVars?: Record<string, number>
      events?: { onReady?: (event: { target: YTPlayer }) => void }
    },
  ) => YTPlayer
}

declare global {
  interface Window {
    YT?: YTNamespace
    onYouTubeIframeAPIReady?: () => void
  }
}

let apiReady: Promise<YTNamespace> | null = null

function loadYouTubeApi(): Promise<YTNamespace> {
  if (window.YT?.Player) return Promise.resolve(window.YT)
  apiReady ??= new Promise((resolve) => {
    window.onYouTubeIframeAPIReady = () => resolve(window.YT!)
    const script = document.createElement('script')
    script.src = 'https://www.youtube.com/iframe_api'
    document.head.appendChild(script)
  })
  return apiReady
}

export interface PlayerHandle {
  seekTo(seconds: number): void
}

interface Props {
  videoId: string
  startAt?: number
  ref?: Ref<PlayerHandle>
}

export function YouTubePlayer({ videoId, startAt, ref }: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const readyPlayer = useRef<YTPlayer | null>(null)
  // A seek requested before the player finished loading is applied once it is ready.
  const pendingSeek = useRef<number | null>(null)

  useEffect(() => {
    let cancelled = false
    let player: YTPlayer | null = null
    const mount = document.createElement('div')
    containerRef.current?.appendChild(mount)

    loadYouTubeApi().then((YT) => {
      if (cancelled) return
      player = new YT.Player(mount, {
        videoId,
        playerVars: { start: Math.floor(startAt ?? 0), rel: 0 },
        events: {
          onReady: ({ target }) => {
            readyPlayer.current = target
            if (pendingSeek.current !== null) {
              target.seekTo(pendingSeek.current, true)
              target.playVideo()
              pendingSeek.current = null
            }
          },
        },
      })
    })

    return () => {
      cancelled = true
      readyPlayer.current = null
      player?.destroy()
      mount.remove()
    }
  }, [videoId, startAt])

  useImperativeHandle(ref, () => ({
    seekTo(seconds: number) {
      const player = readyPlayer.current
      if (!player) {
        pendingSeek.current = seconds
        return
      }
      player.seekTo(seconds, true)
      player.playVideo()
    },
  }))

  return <div className="player" ref={containerRef} />
}
