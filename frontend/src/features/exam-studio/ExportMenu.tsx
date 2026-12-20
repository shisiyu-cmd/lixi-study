import { ChevronDown, Download, FileSpreadsheet, FileText, Printer } from 'lucide-react'
import { useState, useId, useRef, useEffect } from 'react'
import { Button, Collapse, Select } from '../../components/ui'

export function ExportMenu({ download, onDownload }: {
  download: string
  onDownload: (kind: string, layout?: string) => Promise<void>
}) {
  const [exportOpen, setExportOpen] = useState(false)
  const exportRef = useRef<HTMLDivElement>(null)
  const exportId = useId()
  useEffect(() => {
    if (!exportOpen) return
    const timer = window.setTimeout(
      () =>
        exportRef.current
          ?.querySelector('.export-list')
          ?.scrollIntoView({ block: 'nearest', behavior: 'instant' }),
      330,
    )
    const dismiss = (e: PointerEvent) => {
      if (!exportRef.current?.contains(e.target as Node)) setExportOpen(false)
    }
    const key = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setExportOpen(false)
        exportRef.current?.querySelector('button')?.focus()
      }
    }
    document.addEventListener('pointerdown', dismiss)
    document.addEventListener('keydown', key)
    return () => {
      window.clearTimeout(timer)
      document.removeEventListener('pointerdown', dismiss)
      document.removeEventListener('keydown', key)
    }
  }, [exportOpen])
  const [wordLayout, setWordLayout] = useState('a4_double')
  return (
    <div ref={exportRef} className="relative">
      <Button
        variant="primary"
        type="button"
        aria-expanded={exportOpen}
        loading={!!download}
        aria-controls={exportId}
        onClick={() => setExportOpen(!exportOpen)}
      >
        <Download size={15} />
        {download ? '正在导出…' : '下载 / 导出'}
        <ChevronDown size={14} />
      </Button>
      <div className="export-menu">
        <Collapse open={exportOpen} id={exportId}>
          <div
            className="export-list"
            onClick={(e) => {
              if ((e.target as HTMLElement).closest('button')) setExportOpen(false)
            }}
          >
            <h4>试卷 PDF</h4>
            <Button
              variant="glass"
              size="sm"
              type="button"
              disabled={!!download} onClick={() => onDownload('student', 'a4_single')}
            >
              <Printer className="w-3.5 h-3.5" />
              学生 PDF (A4)
            </Button>
            <Button
              variant="secondary"
              size="sm"
              type="button"
              disabled={!!download} onClick={() => onDownload('student', 'a4_double')}
            >
              A4 双栏 PDF
            </Button>
            <Button
              variant="secondary"
              size="sm"
              type="button"
              disabled={!!download} onClick={() => onDownload('student', 'a3_double')}
            >
              A3 双栏 PDF
            </Button>
            <Button
              variant="secondary"
              size="sm"
              type="button"
              disabled={!!download} onClick={() => onDownload('key', 'a4_single')}
            >
              <Download className="w-3.5 h-3.5" />
              教师解析 PDF
            </Button>
            <h4>可编辑 Word</h4>{' '}
            <Select
              aria-label="Word 版式"
              value={wordLayout}
              onChange={(e) => setWordLayout(e.target.value)}
            >
              <option value="a4_single">Word · A4 单栏</option>
              <option value="a4_double">Word · A4 双栏</option>
              <option value="a3_double">Word · A3 横向双栏</option>
            </Select>
            <Button
              variant="secondary"
              size="sm"
              type="button"
              disabled={!!download} onClick={() => onDownload('word', wordLayout)}
            >
              <FileText className="w-3.5 h-3.5" />
              学生 Word
            </Button>
            <Button size="sm" type="button" disabled={!!download} onClick={() => onDownload('answers', wordLayout)}>
              解析 Word
            </Button>
            <h4>答题与教研资料</h4>{' '}
            <Button variant="secondary" size="sm" type="button" disabled={!!download} onClick={() => onDownload('sheet')}>
              <FileSpreadsheet className="w-3.5 h-3.5" />
              标准答题卡 PDF
            </Button>
            <Button variant="secondary" size="sm" type="button" disabled={!!download} onClick={() => onDownload('spec')}>
              <FileSpreadsheet className="w-3.5 h-3.5" />
              细目表 Excel
            </Button>
            <Button size="sm" type="button" disabled={!!download} onClick={() => onDownload('zip')}>
              打包 ZIP
            </Button>
          </div>
        </Collapse>
      </div>
    </div>
  )
}
