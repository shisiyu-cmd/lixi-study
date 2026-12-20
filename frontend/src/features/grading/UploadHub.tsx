import { Card, LoadIssue, Skeleton, SegmentedControl, Switch } from '../../components/ui'

import { ClassUpload } from './ClassUpload'
import { OmrBatch } from './OmrBatch'
import { SingleUpload } from './SingleUpload'
import { SubmissionDetailReview } from './SubmissionDetailReview'
import { SubmissionHistory } from './SubmissionHistory'
import { useGrading, type Props } from './useGrading'
export function UploadHub(props: Props) {
  const model = useGrading(props)
  const {
    uploadTab,
    setUploadTab,
    uploadError,
    setUploadError,
    demoMode,
    setDemoMode,
    batchDemo,
    setBatchDemo,
    uploading,
    batchBusy,
  } = model
  return (
    <div className="space-y-4">
      <Card>
        <div className="flex items-center justify-between flex-wrap gap-3 border-b border-slate-100 pb-4">
          <SegmentedControl
            label="上传方式"
            value={uploadTab}
            change={(v) => {
              setUploadTab(v)
              setUploadError(null)
            }}
            disabled={uploading || batchBusy}
            options={[
              { value: 'single', label: '单份自由拍卷' },
              { value: 'batch', label: '整班自由卷' },
              { value: 'omr', label: 'OMR 答题卡' },
            ]}
          />
          {import.meta.env.DEV && uploadTab !== 'omr' && (
            <label className="inline-flex items-center gap-2">
              <Switch
                disabled={uploading || batchBusy}
                checked={uploadTab === 'single' ? demoMode : batchDemo}
                onChange={(e) => (uploadTab === 'single' ? setDemoMode : setBatchDemo)(e.target.checked)}
              />
              无图演示
            </label>
          )}
        </div>
        <div hidden={uploadTab !== 'single'}>
          <SingleUpload {...model} />
        </div>
        <div hidden={uploadTab !== 'batch'}>
          <ClassUpload {...model} />
        </div>
        <div hidden={uploadTab !== 'omr'}>
          <OmrBatch
            changed={() => {
              model.loadList()
              props.onDataChanged()
            }}
          />
        </div>
        {uploadError && <p role="alert">{uploadError}</p>}
      </Card>
      <div id="active-review" className="scroll-mt-24">
        {model.detailLoading ? (
          <Card>
            <Skeleton rows={5} label="正在读取试卷详情" />
          </Card>
        ) : model.detailError ? (
          <Card>
            <LoadIssue message={model.detailError}/>
          </Card>
        ) : (
          <SubmissionDetailReview {...model} />
        )}
      </div>
      <SubmissionHistory {...model} />
    </div>
  )
}
