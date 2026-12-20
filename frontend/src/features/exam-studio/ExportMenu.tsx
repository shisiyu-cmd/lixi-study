import { Download, FileSpreadsheet, FileText, Archive, Printer } from 'lucide-react'
import { useState } from 'react'
import { Button, Modal, Select } from '../../components/ui'
import { layouts, paperSpec, type Layout } from './paperSpecs'

interface Props {
  omr: boolean
  activeLayout: Layout
  download: string
  onDownload: (kind: string, layout?: Layout) => Promise<void>
}

export function ExportMenu({ activeLayout, download, onDownload, omr }: Props) {
  const [open, setOpen] = useState(false)
  const [wordLayout, choose] = useState<Layout>(activeLayout)
  const name = layouts.find((l) => l.value === activeLayout)?.label
  function save(kind: string, layout?: Layout) {
    setOpen(false)
    void onDownload(kind, layout)
  }
  return (
    <>
      <Button
        variant="primary"
        size="sm"
        type="button"
        loading={!!download}
        onClick={() => {
          choose(activeLayout)
          setOpen(true)
        }}
      >
        <Download size={15} />
        {download ? '正在导出…' : '下载 / 导出'}
      </Button>
      <Modal open={open} title={'按当前预览规格导出（' + name + '）'} onClose={() => setOpen(false)}>
        <div className="grid gap-2 sm:grid-cols-2">
          <Button onClick={() => save('student', activeLayout)}>
            <Printer size={15} />
            学生试卷 PDF（{name}）
          </Button>
          <Button onClick={() => save('sheet', activeLayout)}>
            <FileText size={15} />
            配套答题卡 PDF（{paperSpec(activeLayout).name}）
          </Button>
          <Button onClick={() => save('key', activeLayout)}>教师解析 PDF（{name}）</Button>
          <Button variant="primary" onClick={() => save('zip', activeLayout)}>
            <Archive size={15} />
            打包整套 ZIP
          </Button>
        </div>
        <p className="mt-2 text-xs text-slate-500">
          整套包含试卷、解析及配套答题卡。已派发的试卷按整场考试打包。
        </p>
        {omr && (
          <Button className="mt-3" size="sm" onClick={() => save('card')}>
            下载固定版式 OMR 扫描卡
          </Button>
        )}
        <h4 className="mt-5 mb-2 text-sm font-bold">其他规格与可编辑文档</h4>
        <Select
          value={wordLayout}
          aria-label="其他导出规格"
          className="w-full"
          onChange={(e) => choose(e.target.value as Layout)}
        >
          {layouts.map((l) => (
            <option key={l.value} value={l.value}>
              {l.label}
            </option>
          ))}
        </Select>
        <div className="grid gap-2 mt-3 sm:grid-cols-2">
          <Button size="sm" onClick={() => save('student', wordLayout)}>
            学生试卷 PDF
          </Button>
          <Button size="sm" onClick={() => save('key', wordLayout)}>
            教师解析 PDF
          </Button>
          <Button size="sm" onClick={() => save('sheet', wordLayout)}>
            {paperSpec(wordLayout).name} 答题卡 PDF
          </Button>
          <Button size="sm" onClick={() => save('word', wordLayout)}>
            学生试卷 Word
          </Button>
          <Button size="sm" onClick={() => save('answers', wordLayout)}>
            教师解析 Word
          </Button>
          <Button size="sm" onClick={() => save('spec')}>
            <FileSpreadsheet size={14} />
            双向细目表 Excel
          </Button>
        </div>
      </Modal>
    </>
  )
}
