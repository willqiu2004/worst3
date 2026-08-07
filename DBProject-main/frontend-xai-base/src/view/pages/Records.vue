<template>
  <div class="page">
    <div class="page-heading">
      <div>
        <h1>服药记录与依从性</h1>
        <p>{{ isDoctor ? '选择已绑定患者，查看其日历、周月依从率及漏服规律。' : '按日历查看每日完成情况，并分析周/月依从率及易漏服规律。' }}</p>
      </div>
    </div>

    <div v-if="usesElderSelector" class="toolbar">
      <el-select v-model="selectedElderId" placeholder="请选择已绑定老人" @change="loadAll">
        <el-option v-for="elder in elders" :key="elder.id" :label="elder.name + '（' + elder.phone + '）'" :value="elder.id"></el-option>
      </el-select>
    </div>

    <section class="metric-grid">
      <div class="metric-card">
        <div class="metric-label">本周依从率</div>
        <div class="metric-value">{{ rateText(summary.weekRate || summary.week_rate || (summary.week && summary.week.rate)) }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">本月依从率</div>
        <div class="metric-value">{{ rateText(summary.monthRate || summary.month_rate || (summary.month && summary.month.rate)) }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">本月按时服药率</div>
        <div class="metric-value success">{{ rateText(summary.monthOnTimeRate) }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">本月漏服率</div>
        <div class="metric-value danger">{{ rateText(summary.monthMissedRate) }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">本月应服</div>
        <div class="metric-value">{{ summary.due || summary.monthDue || summary.month_due || 0 }}<small> 次</small></div>
      </div>
      <div class="metric-card">
        <div class="metric-label">本月漏服</div>
        <div class="metric-value danger">{{ summary.missed || summary.monthMissed || summary.month_missed || 0 }}<small> 次</small></div>
      </div>
    </section>

    <div class="two-column records-grid">
      <el-card class="section-card calendar-card" shadow="never" v-loading="loading">
        <div slot="header" class="card-title">
          <span><i class="el-icon-date"></i> 每日完成情况</span>
          <span class="calendar-legend">
            <i class="legend complete"></i>完成
            <i class="legend partial"></i>有漏服
            <i class="legend none"></i>无任务
          </span>
        </div>
        <el-calendar v-model="calendarDate">
          <template slot="dateCell" slot-scope="{ data }">
            <div class="date-cell" :class="dayClass(data.day)">
              <span>{{ data.day.split('-').slice(2).join('') }}</span>
              <small v-if="calendarMap[data.day]">{{ dayText(calendarMap[data.day]) }}</small>
            </div>
          </template>
        </el-calendar>
      </el-card>

      <div>
        <el-card class="section-card" shadow="never">
          <div slot="header" class="card-title">
            <span><i class="el-icon-first-aid-kit"></i> 最容易漏服的药品</span>
          </div>
          <div v-if="!missedMedicines.length" class="empty-note">暂无漏服药品数据</div>
          <div
            v-for="(item, index) in missedMedicines"
            :key="medicineKey(item, index)"
            class="rank-row">
            <span class="rank-index">{{ index + 1 }}</span>
            <span class="rank-name">
              {{ item.name || item.medicineName || item.medicine_name || item }}
              <small v-if="item.specification">（{{ item.specification }}）</small>
            </span>
            <strong>{{ item.count || item.missedCount || item.missed_count || 0 }} 次</strong>
          </div>
        </el-card>

        <el-card class="section-card" shadow="never">
          <div slot="header" class="card-title">
            <span><i class="el-icon-time"></i> 最容易漏服的时间段</span>
          </div>
          <div v-if="!missedPeriods.length" class="empty-note">暂无漏服时段数据</div>
          <div v-for="(item, index) in missedPeriods" :key="item.period || item.timeSlot || item.time_slot || item.timeRange || index" class="period-row">
            <span>{{ item.period || item.timeSlot || item.time_slot || item.timeRange || item }}</span>
            <el-progress
              :percentage="barPercent(item.count || item.missedCount || item.missed_count)"
              :show-text="false"
              color="#d97706">
            </el-progress>
            <strong>{{ item.count || item.missedCount || item.missed_count || 0 }} 次</strong>
          </div>
        </el-card>
      </div>
    </div>

    <el-card class="section-card formula" shadow="never">
      <i class="el-icon-info"></i>
      <span>依从率 = 实际确认服药次数 ÷ 应服药次数。日历和分析数据均以后台已生成任务为准。</span>
    </el-card>
  </div>
</template>

<script>
import { get } from '@/services/api'
import { listFrom, monthText, percentText } from '@/utils/data'
import { getCurrentUser } from '@/utils/session'
import { calendarDateInTimezone, getTimezone } from '@/utils/timezone'

export default {
  name: 'Records',
  data: function () {
    return {
      user: getCurrentUser() || {},
      elders: [],
      selectedElderId: '',
      summary: {},
      calendarDate: calendarDateInTimezone(getTimezone()),
      calendarMap: {},
      missedMedicines: [],
      missedPeriods: [],
      loading: false
    }
  },
  computed: {
    isChild: function () { return this.user.role === 'child' },
    isDoctor: function () { return this.user.role === 'doctor' },
    usesElderSelector: function () { return this.isChild || this.isDoctor },
    activeElderId: function () { return this.usesElderSelector ? this.selectedElderId : this.user.id },
    maxPeriodCount: function () {
      return Math.max.apply(null, this.missedPeriods.map(function (item) {
        return Number(item.count || item.missedCount || item.missed_count || 0)
      }).concat([1]))
    }
  },
  watch: {
    calendarDate: function (value, oldValue) {
      if (!oldValue || monthText(value) !== monthText(oldValue)) this.loadCalendar()
    }
  },
  created: function () {
    if (this.usesElderSelector) this.loadElders()
    else this.loadAll()
  },
  methods: {
    rateText: percentText,
    loadElders: function () {
      var request = this.isDoctor ? get('/doctor/patients') : get('/family/relations')
      request.then(function (data) {
        var rows = listFrom(data, this.isDoctor ? ['patients', 'items'] : ['relations', 'items'])
        if (!this.isDoctor) {
          rows = rows.filter(function (item) {
            return ['accepted', 'active', '已绑定', '已同意', 1].indexOf(item.status || item.relationStatus) !== -1
          })
        }
        this.elders = rows.map(function (item) {
          // family/relations 中 item.id 是“家庭关系 ID”，不能当作老人 ID。
          // 老人 ID 必须取 elder.id 或顶层 elderId/elder_id；医生患者列表同样
          // 兼容嵌套和扁平两种响应格式。
          var elder = item.elder || item.patient || {}
          return {
            id: elder.id || elder.elderId || elder.elder_id || item.elderId || item.elder_id,
            name: elder.name || item.elderName || item.elder_name || item.name || '老人',
            phone: elder.phone || item.elderPhone || item.elder_phone || item.phone || ''
          }
        }).filter(function (elder) { return Boolean(elder.id) })
        if (this.elders.length) {
          this.selectedElderId = this.elders[0].id
          this.loadAll()
        }
      }.bind(this)).catch(function (error) { this.$message.error(error.message) }.bind(this))
    },
    loadAll: function () {
      if (!this.activeElderId) return
      this.loading = true
      Promise.all([
        get('/statistics/summary', { elderId: this.activeElderId, period: 'week' }),
        get('/statistics/summary', { elderId: this.activeElderId, period: 'month' }),
        get('/statistics/calendar', { elderId: this.activeElderId, month: monthText(this.calendarDate) }),
        get('/statistics/missed-analysis', { elderId: this.activeElderId, period: 'month' })
      ]).then(function (results) {
        var week = results[0] || {}
        var month = results[1] || {}
        this.summary = {
          weekRate: week.adherenceRate || week.adherence_rate || 0,
          monthRate: month.adherenceRate || month.adherence_rate || 0,
          monthOnTimeRate: month.onTimeRate || month.on_time_rate || 0,
          monthMissedRate: month.missedRate || month.missed_rate || 0,
          due: month.shouldTake || month.should_take || 0,
          taken: month.confirmed || 0,
          missed: month.missed || 0,
          week: week,
          month: month
        }
        this.setCalendar(results[2])
        var analysis = results[3] || {}
        this.missedMedicines = listFrom(analysis.medicines || analysis, ['medicines', 'missedMedicines', 'medicineRanking'])
        this.missedPeriods = listFrom(analysis.timeSlots || analysis.periods || analysis, ['timeSlots', 'periods', 'missedPeriods', 'timePeriods'])
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.loading = false
      }.bind(this))
    },
    loadCalendar: function () {
      if (!this.activeElderId) return
      get('/statistics/calendar', { elderId: this.activeElderId, month: monthText(this.calendarDate) })
        .then(this.setCalendar)
        .catch(function (error) { this.$message.error(error.message) }.bind(this))
    },
    setCalendar: function (data) {
      var map = {}
      var rows = listFrom(data, ['days', 'calendar', 'records', 'items'])
      if (!rows.length && data && typeof data === 'object' && !Array.isArray(data)) {
        rows = Object.keys(data).map(function (day) {
          return Object.assign({ date: day }, typeof data[day] === 'object' ? data[day] : { rate: data[day] })
        })
      }
      rows.forEach(function (item) {
        var date = item.date || item.day || item.taskDate || item.task_date
        if (date) map[String(date).slice(0, 10)] = item
      })
      this.calendarMap = map
    },
    dayClass: function (day) {
      var item = this.calendarMap[day]
      if (!item || Number(item.due || item.shouldTake || item.should_take || item.total || 0) === 0) return 'day-none'
      var missed = Number(item.missed || item.missedCount || item.missed_count || 0)
      var rate = Number(item.rate || item.completionRate || item.completion_rate || 0)
      var rateComplete = rate >= 100
      if (!missed && (rateComplete || Number(item.confirmed || item.taken || 0) >= Number(item.due || item.shouldTake || item.should_take || item.total || 0))) return 'day-complete'
      return 'day-partial'
    },
    dayText: function (item) {
      var due = item.due || item.shouldTake || item.should_take || item.total || 0
      if (!Number(due)) return '无任务'
      var taken = item.confirmed || item.taken || 0
      return taken + '/' + due
    },
    medicineKey: function (item, index) {
      if (!item || typeof item !== 'object') return String(item) + '|' + index
      return [
        item.id || '',
        item.name || item.medicineName || item.medicine_name || '',
        item.specification || '',
        index
      ].join('|')
    },
    barPercent: function (count) {
      return Math.round(Number(count || 0) / this.maxPeriodCount * 100)
    }
  }
}
</script>

<style scoped>
.metric-value small {
  color: #697a73;
  font-size: 14px;
  font-weight: 500;
}

.metric-value.danger {
  color: #c2413a;
}

.metric-value.success {
  color: #24755d;
}

.records-grid {
  grid-template-columns: minmax(500px, 1.2fr) minmax(300px, .8fr);
}

.calendar-legend {
  color: #697a73;
  font-size: 11px;
  font-weight: 400;
}

.legend {
  display: inline-block;
  width: 8px;
  height: 8px;
  margin: 0 4px 0 9px;
  border-radius: 50%;
}

.legend.complete { background: #4b9a78; }
.legend.partial { background: #d97706; }
.legend.none { background: #d6dfdb; }

.date-cell {
  display: flex;
  flex-direction: column;
  justify-content: center;
  height: 100%;
  min-height: 52px;
  padding: 4px;
  border-radius: 7px;
}

.date-cell small {
  margin-top: 4px;
  font-size: 10px;
}

.date-cell.day-complete {
  color: #185844;
  background: #e8f5ef;
}

.date-cell.day-partial {
  color: #9d5706;
  background: #fff1dd;
}

.date-cell.day-none {
  color: #87958f;
}

.rank-row,
.period-row {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 50px;
  border-bottom: 1px solid #edf2ef;
}

.rank-row:last-child,
.period-row:last-child {
  border-bottom: 0;
}

.rank-index {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border-radius: 50%;
  color: #9d5706;
  background: #fff1dd;
  font-weight: 800;
}

.rank-name,
.period-row span {
  flex: 1;
}

.rank-row strong,
.period-row strong {
  color: #c2413a;
  font-size: 13px;
}

.period-row .el-progress {
  width: 90px;
}

.formula {
  color: #49665c;
  background: #f7fbf9;
}

.formula i {
  margin-right: 8px;
  color: #24755d;
}

@media (max-width: 900px) {
  .records-grid {
    grid-template-columns: 1fr;
  }
}
</style>
