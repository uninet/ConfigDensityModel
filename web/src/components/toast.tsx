import { useEffect, useRef, useSyncExternalStore } from "react"

/**
 * 全站 toast（CF-15）：与原型 site.js 的 toast() 语义一致。
 *
 * - 单例容器，role=status / aria-live=polite / aria-atomic=true，读屏会播报。
 * - 同一时刻只显示一条，2 秒后淡出；连续触发会重置计时器（原型用 clearTimeout）。
 * - 模块级 store 让吸底条、各页「加入对比」按钮都能调用同一个 showToast()，
 *   而视图只在 AppShell 里挂一份。
 */
type ToastState = { message: string; version: number }
const HIDDEN: ToastState = { message: "", version: 0 }
let state: ToastState = HIDDEN
const listeners = new Set<() => void>()
let timer: ReturnType<typeof setTimeout> | undefined

function emit(): void {
  for (const listener of listeners) listener()
}

export function showToast(message: string): void {
  if (typeof window === "undefined") return
  state = { message, version: state.version + 1 }
  emit()
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => {
    state = { message: "", version: state.version }
    emit()
  }, 2000)
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

function getSnapshot(): ToastState {
  return state
}

export function ToastViewport() {
  const toast = useSyncExternalStore(subscribe, getSnapshot, () => HIDDEN)
  const timerRef = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)

  // 组件侧不重复计时（showToast 里已有），这里只在卸载时清理以防泄漏。
  useEffect(() => () => {
    if (timerRef.current) clearTimeout(timerRef.current)
  }, [])

  return (
    <div
      className="toast-region"
      role="status"
      aria-live="polite"
      aria-atomic="true"
    >
      {toast.message ? (
        <div className="toast">
          <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true" fill="none">
            <path d="m3 8.4 3.1 3.1L13 4.8" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          {toast.message}
        </div>
      ) : null}
    </div>
  )
}
