import { CupSoda, Heart } from 'lucide-react'
import sponsorQrUrl from '../assets/sponsor-milk-tea.jpg'
import { Button, Card, Modal } from './ui'

export function SponsorMilkTeaContent() {
  return (
    <div className="space-y-4 text-center">
      <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-50 border border-amber-200/90 text-amber-900 text-xs font-semibold">
        <CupSoda className="w-3.5 h-3.5 text-amber-600" />
        <span>开源免费维护 · 感谢支持</span>
      </div>

      <p className="text-[13px] text-slate-600 leading-relaxed max-w-sm mx-auto">
        如果「理析学情」帮你省下了备课、出卷或阅卷的时间，欢迎用微信扫一扫，请开发者喝杯奶茶。
      </p>

      <div className="mx-auto w-full max-w-[264px] rounded-2xl overflow-hidden bg-[#1e1e1e] shadow-[0_14px_34px_-14px_rgba(120,53,15,0.38)] ring-1 ring-amber-200/80">
        <img
          src={sponsorQrUrl}
          alt="微信赞赏码：十四宇（是小笙啊）"
          className="w-full h-auto block select-none"
          loading="eager"
          decoding="async"
        />
      </div>

      <div className="space-y-1">
        <div className="text-xs font-semibold text-slate-800 inline-flex items-center gap-1.5">
          <Heart className="w-3.5 h-3.5 text-rose-500 fill-rose-500" />
          <span>微信扫一扫 · 十四宇 的赞赏码</span>
        </div>
        <p className="text-[11px] text-slate-400 leading-5">
          纯属自愿赞赏，全部功能永久免费开源，不影响任何使用体验。
        </p>
      </div>
    </div>
  )
}

export function SponsorMilkTeaModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <Modal open={open} onClose={onClose} title="请开发者喝奶茶" width="max-w-md">
      <div className="space-y-4">
        <SponsorMilkTeaContent />
        <div className="flex justify-center pt-1">
          <Button variant="secondary" size="sm" type="button" onClick={onClose}>
            收起赞赏码
          </Button>
        </div>
      </div>
    </Modal>
  )
}

export function SponsorMilkTeaCard({ onOpen }: { onOpen: () => void }) {
  return (
    <Card className="p-4 border-amber-200/80 bg-gradient-to-r from-amber-50/75 via-white to-orange-50/45 flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-3 min-w-0">
        <div className="w-10 h-10 rounded-2xl bg-amber-100/90 text-amber-700 border border-amber-200/80 flex items-center justify-center shrink-0">
          <CupSoda className="w-5 h-5" />
        </div>
        <div className="min-w-0">
          <div className="text-sm font-bold text-slate-900">请开发者喝杯奶茶</div>
          <p className="text-xs text-slate-600 mt-0.5 leading-relaxed">
            「理析学情」完全开源免费；如果它确实帮到了你的日常教学，欢迎随缘请作者喝杯奶茶。
          </p>
        </div>
      </div>
      <Button
        variant="glass"
        size="sm"
        type="button"
        onClick={onOpen}
        className="border-amber-300/80 text-amber-900 hover:bg-amber-50 shrink-0"
      >
        <CupSoda className="w-3.5 h-3.5 text-amber-600" />
        打开赞赏码
      </Button>
    </Card>
  )
}
