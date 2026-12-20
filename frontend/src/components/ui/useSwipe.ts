import { useRef, type TouchEvent } from 'react'
export function useSwipe(change: (offset: number) => void) {
  const start = useRef<{ x: number; y: number } | null>(null)
  return {
    onTouchStart(e: TouchEvent) {
      start.current = null
      if (
        e.touches.length !== 1 ||
        !(e.target instanceof Element) ||
        e.target.closest('input,button,select,textarea,dialog,a,canvas,svg,summary,[data-no-swipe]')
      )
        return
      for (let el: Element | null = e.target; el && el !== e.currentTarget; el = el.parentElement) {
        if (el.scrollWidth > el.clientWidth + 2 && /auto|scroll/.test(getComputedStyle(el).overflowX)) return
      }
      const p = e.touches[0]
      start.current = { x: p.clientX, y: p.clientY }
    },
    onTouchEnd(e: TouchEvent) {
      const first = start.current
      start.current = null
      if (!first || e.changedTouches.length !== 1 || e.currentTarget.querySelector('[data-unsaved]')) return
      const p = e.changedTouches[0],
        dx = p.clientX - first.x,
        dy = p.clientY - first.y
      if (Math.abs(dx) > 76 && Math.abs(dx) > 2 * Math.abs(dy)) {
        change(dx < 0 ? 1 : -1)
      }
    },
    onTouchCancel() {
      start.current = null
    },
  }
}
