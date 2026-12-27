const codes = ['math', 'physics', 'chemistry', 'biology']
const initial = {
  role: 'student',
  logged: false,
  students: [],
  index: 0,
  subjects: ['数学', '物理', '化学', '生物'],
  subject: 1,
  tabs: ['学情', '错题', '练习', '知识库'],
  report: null,
  panorama: null,
  showPanorama: false,
  selectedBox: null,
  knowledgeNodes: [],
  knowledgeQuery: '',
  selectedNode: null,
  nodeCard: null,
  nodeExperiment: null,
  experiments: [],
  mistakes: [],
  papers: [],
  paper: null, conflict: false, priorAnswers: [],
  score: null,
  msg: '',
  busy: false,
}
Page({
  data: { ...initial, tab: 0 },
  async run(fn) {
    if (this.data.busy) return
    this.setData({ busy: true, msg: '' })
    try {
      await fn()
    } catch (e) {
      this.setData({ msg: e.message || '服务暂时不可用，请检查网络' })
    } finally {
      this.setData({ busy: false })
    }
  },
  call(path, data) {
    if (!getApp().globalData.baseURL) return Promise.reject(Error('请先在部署配置中设置学校的 HTTPS 服务地址'))
    return new Promise((resolve, reject) =>
      wx.request({
        url: getApp().globalData.baseURL + path,
        method: data ? 'POST' : 'GET',
        data,
        header: {
          'X-Portal': this.data.role,
          ...(this.token ? { Authorization: 'Bearer ' + this.token } : {}),
        },
        success: (r) => {
          if (r.statusCode === 401 && this.token) this.logout()
          if (r.statusCode >= 400)
            reject(Object.assign(Error(typeof r.data.detail === 'string' ? r.data.detail : '请检查输入'), { status: r.statusCode }))
          else resolve(r.data)
        },
        fail: () => reject(Error('连接失败，请检查网络和服务地址')),
      }),
    )
  },
  switchRole(e) {
    if (!this.data.busy) this.setData({ role: e.currentTarget.dataset.role, msg: '' })
  },
  login(e) {
    return this.run(async () => {
      const { account, password } = e.detail.value
      const isPin = this.data.role === 'student' && /^[A-Z2-9]{8}$/i.test(account) && /^\d{6}$/.test(password)
      const res = isPin
        ? await this.call('/auth/study', { sid: account, pin: password })
        : await this.call('/auth/login', { phone_or_email: account, password })
      if ((res.user.default_portal === 'student') !== (this.data.role === 'student'))
        throw Error('请切换到对应身份')
      this.token = res.access_token
      this.setData({ logged: true })
      await this.load()
    })
  },
  logout() {
    this.token = ''
    this.setData({ ...initial, tab: 0 })
  },
  bind(e) {
    return this.run(async () => {
      await this.call('/parent/bind', { bind_code: e.detail.value.code })
      await this.load()
    })
  },
  async load() {
    const students = await this.call('/parent/students')
    this.setData({ students, index: 0 })
    if (students.length) await this.refresh()
  },
  async refresh() {
    const { students, index, subject } = this.data
    const id = students[index].id,
      query = '?subject=' + codes[subject]
    this.setData({ report: null, paper: null, papers: [], conflict: false, priorAnswers: [], mistakes: [], selectedBox: null })
    const [report, mistakes, papers, panorama] = await Promise.all([
      this.call('/analytics/students/' + id + query),
      this.call('/students/' + id + '/mistakes' + query),
      this.call('/papers' + query + '&student_id=' + id),
      this.call('/analytics/students/' + id + '/panorama').catch(() => null),
    ])
    this.setData({ report, mistakes, papers, panorama })
    if (this.data.tab === 3) await this.loadKnowledge()
  },
  togglePanorama() {
    this.setData({ showPanorama: !this.data.showPanorama })
  },
  inspectBox(e) {
    const idx = Number(e.currentTarget.dataset.idx)
    const list = (this.data.report && this.data.report.weak_points) || []
    this.setData({ selectedBox: list[idx] || null })
  },
  closeBox() {
    this.setData({ selectedBox: null })
  },
  change(e) {
    return this.run(async () => {
      this.setData({ [e.currentTarget.dataset.field]: Number(e.detail.value), score: null })
      await this.refresh()
    })
  },
  tab(e) {
    const idx = Number(e.currentTarget.dataset.key)
    if (this.data.busy) return
    this.setData({ tab: idx, paper: null, score: null })
    if (idx === 3) return this.run(async () => this.loadKnowledge())
  },
  async loadKnowledge() {
    const { students, index, subject, knowledgeQuery } = this.data
    const student = students[index]
    if (!student) return
    const stage = student.stage || 'senior'
    const q = encodeURIComponent((knowledgeQuery || '').trim())
    const [nodes, exps] = await Promise.all([
      this.call(`/catalog?stage=${stage}&subject=${codes[subject]}&book=6&q=${q}`),
      this.call(`/knowledge/experiments?stage=${stage}&subject=${codes[subject]}`),
    ])
    const experiments = (exps && exps.items) || []
    this._stage = stage
    this._experiments = experiments
    const prev = this.data.selectedNode
    const selected = (prev && nodes.find((n) => n.id === prev.id)) || nodes[0] || null
    this.setData({ knowledgeNodes: nodes || [], experiments })
    if (selected) await this.pickNode(selected)
    else this.setData({ selectedNode: null, nodeCard: null, nodeExperiment: null })
  },
  async pickNode(node) {
    if (!node) return
    const res = await this.call('/knowledge/cards/' + node.id)
    const exp = (this._experiments || []).find((e) => e.node_code === node.code) || null
    this.setData({ selectedNode: node, nodeCard: res.card || null, nodeExperiment: exp })
  },
  searchKnowledge(e) {
    return this.run(async () => {
      this.setData({ knowledgeQuery: (e.detail.value.q || '').trim() })
      await this.loadKnowledge()
    })
  },
  selectKnowledge(e) {
    const id = Number(e.currentTarget.dataset.id)
    const node = (this.data.knowledgeNodes || []).find((n) => n.id === id)
    return this.run(async () => this.pickNode(node))
  },
  openNodeExperiment(e) {
    const code = e.currentTarget.dataset.code
    const exp = (this.data.experiments || []).find((x) => x.node_code === code)
    if (exp) this.setData({ nodeExperiment: exp })
  },
  generate(e) {
    const nodeId = e && e.currentTarget && e.currentTarget.dataset ? Number(e.currentTarget.dataset.node || 0) : 0
    return this.run(async () => {
      const { students, index, subject, role } = this.data
      const payload = {
        student_id: students[index].id,
        subject: codes[subject],
        count: role === 'student' ? 3 : 5,
      }
      if (nodeId) payload.node_id = nodeId
      const [paper] = await this.call('/papers', payload)
      await this.refresh()
      this.setData({
        tab: 2,
        paper,
        score: null,
        selectedBox: null,
        msg: role === 'parent' ? '已派发到孩子的练习列表' : '已生成靶向变式自测卷',
      })
    })
  },
  open(e) {
    return this.run(async () => {
      const paper = this.data.papers[e.currentTarget.dataset.key]
      const score = paper.submission ? await this.call('/submissions/' + paper.submission) : null
      this.setData({ paper, score, conflict: false, priorAnswers: [] })
    })
  },
  submit(e) {
    return this.run(async () => {
      const { paper } = this.data
      const answers = paper.items.map((item, i) => {
        if (item.kind === 'multi_blank' && item.sub_questions && item.sub_questions.length) {
          const parts = item.sub_questions.map((_, si) => (e.detail.value['q' + i + '__' + si] || '').trim())
          if (parts.some(value => !value)) throw Error('第 ' + (i + 1) + ' 题还有空未填写')
          return parts.join(' || ')
        }
        return (e.detail.value['q' + i] || '').trim()
      })
      if (answers.some((a) => !a)) throw Error('请完成所有题目')
      let score
      try {
        score = await this.call('/papers/' + paper.id + '/submit', {
          answers, expected_revision: paper.revision, manifest_version: paper.manifest_version,
          slot_ids: paper.items.map((item, i) => item.slot_id || 's' + (i + 1)),
        })
      } catch (e) {
        if (e.status !== 409) throw e
        // Never reapply answers by position after an edit. Keep the original form mounted.
        this.setData({ conflict: true, priorAnswers: answers })
        throw Error('试卷已修改或已提交，答案仍在本页，请加载最新版逐题核对。')
      }
      await this.refresh()
      this.setData({ paper, score, conflict: false, priorAnswers: [] })
    })
  },
  latestPaper() {
    return this.run(async () => {
      const paper = await this.call('/papers/' + this.data.paper.id)
      const score = paper.submission ? await this.call('/submissions/' + paper.submission) : null
      this.setData({ paper: null })
      this.setData({ paper, score, conflict: false, msg: '已加载最新试卷，请核对题序和题干' })
    })
  },
  photo() {
    return this.run(async () => {
      const { students, index, subject, role } = this.data
      const selection = await wx.chooseMedia({ count: 1, mediaType: ['image'] })
      await new Promise((resolve, reject) =>
        wx.uploadFile({
          url: getApp().globalData.baseURL + '/submissions/upload',
          name: 'files',
          filePath: selection.tempFiles[0].tempFilePath,
          formData: { student_id: String(students[index].id), subject: codes[subject], title: '拍卷复盘' },
          header: { Authorization: 'Bearer ' + this.token, 'X-Portal': role },
          success: (r) =>
            r.statusCode === 200 ? resolve() : reject(Error('上传失败，请确认服务配置或联系老师')),
          fail: () => reject(Error('上传失败')),
        }),
      )
      await this.refresh()
      this.setData({ msg: '已上传，等待老师复核' })
    })
  },
})
