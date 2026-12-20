import { BarChart, LineChart, RadarChart } from 'echarts/charts'
import { GridComponent, RadarComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { useEffect, useRef } from 'react'
echarts.use([
  BarChart,
  LineChart,
  RadarChart,
  GridComponent,
  RadarComponent,
  TooltipComponent,
  CanvasRenderer,
])

const tooltipStyle = {
  confine: true,
  backgroundColor: '#ffffff',
  borderColor: '#e2e8f0',
  padding: [10, 14],
  extraCssText: 'box-shadow:0 5px 18px #0f172a14;border-radius:12px;max-width:95%;white-space:normal;',
  textStyle: { fontSize: 12, color: '#1e293b' },
}
function observeChart(chart: echarts.ECharts) {
  const observer = new ResizeObserver(() => chart.resize())
  observer.observe(chart.getDom())
  return () => {
    observer.disconnect()
    chart.dispose()
  }
}

interface RadarProps {
  modules: { module: string; mastery_score: number }[]
  accentColor: string
}

export function ModuleRadarChart({ modules, accentColor }: RadarProps) {
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!ref.current || modules.length === 0) return
    const chart = echarts.init(ref.current)

    // ECharts radar looks best with >=3 indicators; fall back to horizontal bar if <3 modules
    if (modules.length < 3) {
      chart.setOption({
        animation: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
        grid: { left: 90, right: 24, top: 16, bottom: 24 },
        xAxis: { type: 'value', max: 100, splitLine: { lineStyle: { color: '#F1F5F9' } } },
        yAxis: {
          type: 'category',
          data: modules.map((m) => m.module),
          axisLine: { show: false },
          axisTick: { show: false },
        },
        tooltip: { ...tooltipStyle, trigger: 'axis', valueFormatter: (v: unknown) => `${v}%` },
        series: [
          {
            type: 'bar',
            barWidth: 18,
            data: modules.map((m) => ({
              value: m.mastery_score,
              itemStyle: {
                color: m.mastery_score < 60 ? '#E11D48' : m.mastery_score < 75 ? '#0284c7' : accentColor,
                borderRadius: [0, 6, 6, 0],
              },
            })),
          },
        ],
      })
    } else {
      const renderRadar = () => {
        const w = ref.current?.clientWidth || 360
        const compact = w < 340
        chart.setOption({
          animation: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
          tooltip: { ...tooltipStyle, trigger: 'item' },
          radar: {
            center: ['50%', '50%'],
            radius: compact ? '48%' : '54%',
            indicator: modules.map((m) => ({ name: m.module, max: 100 })),
            splitNumber: 5,
            axisNameGap: compact ? 6 : 8,
            axisName: {
              formatter: (name: string) => name.match(compact ? /.{1,4}/g : /.{1,5}/g)?.join('\n') || name,
              color: '#334155',
              fontSize: compact ? 11 : 12,
              lineHeight: compact ? 13 : 15,
            },
            splitArea: { areaStyle: { color: ['#FFFFFF', '#F8FAFC'] } },
            splitLine: { lineStyle: { color: '#E2E8F0' } },
          },
          series: [
            {
              type: 'radar',
              data: [
                {
                  value: modules.map((m) => m.mastery_score),
                  name: '模块掌握度 (%)',
                  lineStyle: { color: accentColor, width: 2 },
                  itemStyle: { color: accentColor },
                  areaStyle: {
                    color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                      { offset: 0, color: accentColor + '55' },
                      { offset: 1, color: accentColor + '12' },
                    ]),
                  },
                },
              ],
            },
          ],
        })
      }
      renderRadar()
      let lastW = ref.current.clientWidth
      const observer = new ResizeObserver(() => {
        const nextW = ref.current?.clientWidth || 0
        chart.resize()
        if (Math.abs(nextW - lastW) > 1) {
          lastW = nextW
          renderRadar()
        }
      })
      observer.observe(chart.getDom())
      return () => {
        observer.disconnect()
        chart.dispose()
      }
    }

    return observeChart(chart)
  }, [modules, accentColor])

  if (modules.length === 0) {
    return (
      <div className="h-60 flex items-center justify-center text-sm text-slate-400">暂无该学科模块数据</div>
    )
  }

  return <div ref={ref} className="w-full h-64" />
}

interface TrendProps {
  trend: { exam_title: string; exam_date: string; score_rate: number }[]
  accentColor: string
}

export function ScoreTrendChart({ trend, accentColor }: TrendProps) {
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!ref.current || trend.length === 0) return
    const chart = echarts.init(ref.current)
    chart.setOption({
      animation: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
      grid: { left: 46, right: 28, top: 24, bottom: 32 },
      tooltip: {
        ...tooltipStyle,
        trigger: 'axis',
        formatter: (params: unknown) => {
          const p = (params as { dataIndex: number }[])[0]
          const item = trend[p.dataIndex]
          return `<div style="font-size:12px"><b>${echarts.format.encodeHTML(item.exam_title)}</b><br/>日期：${echarts.format.encodeHTML(item.exam_date)}<br/>得分率：<b>${item.score_rate}%</b></div>`
        },
      },
      xAxis: {
        type: 'category',
        data: trend.map((t) => t.exam_date.slice(5)),
        axisLine: { lineStyle: { color: '#CBD5E1' } },
        axisLabel: { color: '#64748B', fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: 100,
        axisLabel: { formatter: '{value}%', color: '#64748B', fontSize: 11 },
        splitLine: { lineStyle: { color: '#F1F5F9' } },
      },
      series: [
        {
          type: 'line',
          smooth: 0.25,
          symbolSize: 8,
          data: trend.map((t) => t.score_rate),
          lineStyle: { color: accentColor, width: 2.5 },
          itemStyle: { color: accentColor },
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: `${accentColor}33` },
              { offset: 1, color: `${accentColor}03` },
            ]),
          },
        },
      ],
    })
    return observeChart(chart)
  }, [trend, accentColor])

  if (trend.length === 0) {
    return (
      <div className="h-60 flex items-center justify-center text-sm text-slate-400">
        上传试卷后自动绘制历次得分率走势
      </div>
    )
  }

  return <div ref={ref} className="w-full h-64" />
}

interface ErrorBarProps {
  distribution: Record<string, number>
}

export function ErrorDistributionChart({ distribution }: ErrorBarProps) {
  const ref = useRef<HTMLDivElement>(null)
  const entries = Object.entries(distribution).sort((a, b) => b[1] - a[1])

  useEffect(() => {
    if (!ref.current || entries.length === 0) return
    const chart = echarts.init(ref.current)
    const applyLayout = () => {
      const w = ref.current?.clientWidth || 400
      const compact = w < 380
      const labelW = compact ? 112 : 148
      chart.setOption({
        animation: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
        grid: { left: labelW + 10, right: compact ? 34 : 40, top: 10, bottom: 24 },
        tooltip: { ...tooltipStyle, trigger: 'axis', valueFormatter: (v: unknown) => `${v} 次` },
        xAxis: {
          type: 'value',
          minInterval: 1,
          splitLine: { lineStyle: { color: '#F1F5F9' } },
          axisLabel: { color: '#64748B', fontSize: 11 },
        },
        yAxis: {
          type: 'category',
          inverse: true,
          data: entries.map(([k]) => k),
          axisLine: { show: false },
          axisTick: { show: false },
          axisLabel: {
            color: '#334155',
            fontSize: compact ? 11 : 12,
            width: labelW,
            overflow: 'break',
            lineHeight: 15,
          },
        },
        series: [
          {
            type: 'bar',
            barWidth: compact ? 13 : 16,
            label: { show: true, position: 'right', color: '#475569', fontSize: 11 },
            data: entries.map(([, v], i) => ({
              value: v,
              itemStyle: {
                color: i === 0 ? '#E11D48' : i === 1 ? '#0284c7' : '#475569',
                borderRadius: [0, 6, 6, 0],
              },
            })),
          },
        ],
      })
    }
    applyLayout()
    let lastW = ref.current.clientWidth
    const observer = new ResizeObserver(() => {
      const nextW = ref.current?.clientWidth || 0
      chart.resize()
      if (Math.abs(nextW - lastW) > 1) {
        lastW = nextW
        applyLayout()
      }
    })
    observer.observe(chart.getDom())
    return () => {
      observer.disconnect()
      chart.dispose()
    }
  }, [distribution])

  if (entries.length === 0) {
    return (
      <div className="h-52 flex items-center justify-center text-sm text-slate-400">暂无失分错因记录</div>
    )
  }

  return <div ref={ref} className="w-full" style={{ height: Math.max(224, entries.length * 43 + 36) }} />
}
