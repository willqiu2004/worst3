<template>
  <div class="page dashboard-page">
    <div class="page-heading">
      <div>
        <h1>{{ isChild ? '老人今日状态' : '今日用药' }}</h1>
        <p>{{ date }} · {{ isChild ? '远程查看已绑定老人的用药完成情况。' : '任务按时间先后排列，服药后请及时确认。' }}</p>
      </div>
      <el-button v-if="!isChild" :icon="voiceEnabled ? 'el-icon-microphone' : 'el-icon-turn-off-microphone'" @click="toggleVoice">
        {{ voiceEnabled ? '语音提醒已开启' : '开启语音提醒' }}
      </el-button>
    </div>

    <div v-if="isChild" class="toolbar">
      <el-select v-model="selectedElderId" placeholder="请选择已绑定老人" @change="loadData">
        <el-option v-for="elder in elders" :key="elder.id" :label="elder.name + '（' + elder.phone + '）'" :value="elder.id"></el-option>
      </el-select>
      <span v-if="!elders.length" class="muted">暂无已同意绑定的老人，请先完成家庭绑定。</span>
    </div>

    <section class="metric-grid">
      <div class="metric-card">
        <div class="metric-label">今日应服</div>
        <div class="metric-value">{{ summary.due || summary.shouldTake || 0 }}<small> 次</small></div>
      </div>
      <div class="metric-card">
        <div class="metric-label">已经服药</div>
        <div class="metric-value success">{{ summary.confirmed || summary.taken || 0 }}<small> 次</small></div>
      </div>
      <div class="metric-card">
        <div class="metric-label">漏服次数</div>
        <div class="metric-value danger">{{ summary.missed || 0 }}<small> 次</small></div>
      </div>
      <div class="metric-card">
        <div class="metric-label">完成率</div>
        <div class="metric-value">{{ completionRate }}</div>
      </div>
    </section>

    <div class="two-column">
      <el-card class="section-card task-card" shadow="never">
        <div slot="header" class="card-title">
          <span><i class="el-icon-time"></i> 今日服药清单</span>
          <el-button type="text" icon="el-icon-refresh" :loading="loading" @click="loadData">刷新</el-button>
        </div>
        <div v-if="!loading && !tasks.length" class="empty-note">
          <i class="el-icon-circle-check empty-icon"></i>
          <p>今天暂无待执行的服药任务</p>
        </div>
        <article v-for="task in tasks" :key="taskId(task)" class="task-row" :class="'task-' + normalizeStatus(task.status)">
          <div class="time-column">
            <strong>{{ taskTime(task) }}</strong>
            <span>{{ mealText(task.mealTiming || task.meal_timing) }}</span>
          </div>
          <div class="task-main">
            <div class="task-name">
              <strong>{{ medicineName(task) }}</strong>
              <el-tag size="mini" :type="statusType(task.status)">{{ statusText(task.status) }}</el-tag>
            </div>
            <p>{{ task.specification || task.medicineSpecification || '-' }} · 每次 {{ task.dose || task.dosage || '-' }}</p>
            <p v-if="task.confirmedAt || task.confirmed_at" class="confirmed">确认时间：{{ displayDateTime(task.confirmedAt || task.confirmed_at) }}</p>
          </div>
          <div v-if="canOperate(task)" class="task-actions">
            <el-button class="take-button" type="primary" icon="el-icon-check" :loading="actingId === taskId(task)" @click="confirmTask(task)">
              {{ normalizeStatus(task.status) === 'missed' ? '补记已服' : '我已服药' }}
            </el-button>
            <el-button v-if="normalizeStatus(task.status) === 'pending'" type="text" class="cancel-button" @click="cancelTask(task)">取消</el-button>
          </div>
        </article>
      </el-card>

      <el-card class="section-card alert-card" shadow="never">
        <div slot="header" class="card-title">
          <span><i class="el-icon-warning-outline"></i> 优先提醒</span>
          <el-tag v-if="alerts.length" type="warning" size="small">{{ alerts.length }} 条</el-tag>
        </div>
        <div v-if="!alerts.length" class="empty-note">目前没有紧急提醒</div>
        <button v-for="(alert, index) in sortedAlerts" :key="alertKey(alert, index)" class="alert-item" type="button" @click="showAlert(alert)">
          <span class="priority-bar" :class="priorityClass(alert.priority)"></span>
          <span class="alert-content">
            <strong>{{ alert.title || alertTitle(alert.type) }}</strong>
            <small>{{ alertDetail(alert) }}</small>
          </span>
          <i class="el-icon-arrow-right"></i>
        </button>
      </el-card>
    </div>
  </div>
</template>

<script>
import { get, post } from '@/services/api'
import { displayDateTime, idOf, listFrom, percentText, todayText } from '@/utils/data'
import { getCurrentUser } from '@/utils/session'
import { formatBackendTime, getTimezone } from '@/utils/timezone'

var STATUS_LABELS = {
  pending: '待服药',
  taken: '已服药',
  confirmed: '已服药',
  delayed: '延迟服药',
  missed: '漏服',
  cancelled: '取消',
  canceled: '取消',
  '待服药': '待服药',
  '已服药': '已服药',
  '延迟服药': '延迟服药',
  '漏服': '漏服',
  '取消': '取消'
}

export default {
  name: 'Dashboard',
  data: function () {
    return {
      user: getCurrentUser() || {},
      elders: [],
      selectedElderId: '',
      date: todayText(),
      summary: { due: 0, taken: 0, missed: 0, completionRate: 0 },
      tasks: [],
      alerts: [],
      loading: false,
      actingId: '',
      voiceEnabled: window.localStorage.getItem('smart_medbox_voice') !== 'off',
      dayChangeTimer: null
    }
  },
  computed: {
    isChild: function () {
      return this.user.role === 'child'
    },
    activeElderId: function () {
      return this.isChild ? this.selectedElderId : this.user.id
    },
    completionRate: function () {
      var due = this.summary.due || this.summary.shouldTake || this.summary.should_take
      var confirmed = this.summary.confirmed || this.summary.taken
      var rate = this.summary.completionRate
      if (rate === null || typeof rate === 'undefined') rate = this.summary.completion_rate
      if (rate === null || typeof rate === 'undefined') rate = this.summary.rate
      if (rate === null || typeof rate === 'undefined') rate = due ? confirmed / due * 100 : 0
      return percentText(rate)
    },
    sortedAlerts: function () {
      return this.alerts.slice().sort(function (a, b) {
        return this.priorityValue(b.priority) - this.priorityValue(a.priority)
      }.bind(this))
    }
  },
  created: function () {
    if (this.isChild) this.loadElders()
    else this.loadData()
    this.dayChangeTimer = window.setInterval(function () {
      var currentDate = todayText()
      if (currentDate !== this.date) {
        this.date = currentDate
        this.loadData()
      }
    }.bind(this), 60000)
  },
  beforeDestroy: function () {
    if (this.dayChangeTimer) window.clearInterval(this.dayChangeTimer)
  },
  methods: {
    displayDateTime: displayDateTime,
    taskId: idOf,
    loadElders: function () {
      get('/family/relations').then(function (data) {
        this.elders = listFrom(data, ['relations', 'items']).filter(function (item) {
          return ['accepted', 'active', '已绑定', '已同意', 1].indexOf(item.status || item.relationStatus) !== -1
        }).map(function (item) {
          return {
            id: item.elderId || item.elder_id || (item.elder && item.elder.id),
            name: item.elderName || item.elder_name || (item.elder && item.elder.name) || '老人',
            phone: item.elderPhone || item.elder_phone || (item.elder && item.elder.phone) || ''
          }
        }).filter(function (item) { return Boolean(item.id) })
        if (this.elders.length) {
          this.selectedElderId = this.elders[0].id
          this.loadData()
        }
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this))
    },
    loadData: function () {
      this.date = todayText()
      if (!this.activeElderId) {
        this.summary = { due: 0, taken: 0, missed: 0, completionRate: 0 }
        this.tasks = []
        this.alerts = []
        return
      }
      this.loading = true
      var params = { date: this.date, elderId: this.activeElderId }
      Promise.all([
        get('/dashboard', params),
        get('/tasks', params)
      ]).then(function (results) {
        var dashboard = results[0] || {}
        var taskData = results[1] || {}
        this.summary = dashboard.summary || dashboard.statistics || dashboard
        this.tasks = listFrom(taskData, ['tasks', 'items'])
        if (!this.tasks.length) this.tasks = listFrom(dashboard, ['tasks'])
        this.tasks.sort(function (a, b) { return this.taskTime(a).localeCompare(this.taskTime(b)) }.bind(this))
        this.alerts = listFrom(dashboard, ['alerts', 'reminders', 'notifications'])
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.loading = false
      }.bind(this))
    },
    normalizeStatus: function (status) {
      var value = String(status || 'pending')
      var map = { '待服药': 'pending', '已服药': 'taken', '延迟服药': 'delayed', '漏服': 'missed', '取消': 'cancelled', confirmed: 'taken', canceled: 'cancelled' }
      return map[value] || value.toLowerCase()
    },
    statusText: function (status) {
      return STATUS_LABELS[status] || STATUS_LABELS[this.normalizeStatus(status)] || status || '待服药'
    },
    statusType: function (status) {
      return { pending: 'warning', taken: 'success', delayed: 'warning', missed: 'danger', cancelled: 'info' }[this.normalizeStatus(status)] || 'info'
    },
    canOperate: function (task) {
      return this.user.role === 'elder' && ['pending', 'missed'].indexOf(this.normalizeStatus(task.status)) !== -1
    },
    medicineName: function (task) {
      return task.medicineName || task.medicine_name || (task.medicine && task.medicine.name) || '未命名药品'
    },
    taskTime: function (task) {
      var value = task.scheduledTime || task.scheduled_time || task.scheduledAt || task.scheduled_at || task.time || ''
      return formatBackendTime(value, getTimezone())
    },
    mealText: function (value) {
      return { before: '餐前', after: '餐后', '餐前': '餐前', '餐后': '餐后' }[value] || '按计划'
    },
    confirmTask: function (task) {
      var id = this.taskId(task)
      this.actingId = id
      post('/tasks/' + id + '/confirm')
        .then(function () {
          this.$message.success('已记录本次服药')
          this.loadData()
        }.bind(this))
        .catch(function (error) { this.$message.error(error.message) }.bind(this))
        .finally(function () { this.actingId = '' }.bind(this))
    },
    cancelTask: function (task) {
      this.$prompt('请简要填写取消原因', '取消本次任务', {
        inputPlaceholder: '例如：医生已调整本次剂量',
        confirmButtonText: '确认取消',
        cancelButtonText: '返回',
        inputValidator: function (value) { return Boolean(value && value.trim()) || '请填写取消原因' }
      }).then(function (result) {
        return post('/tasks/' + this.taskId(task) + '/cancel', { note: result.value })
      }.bind(this)).then(function () {
        this.$message.success('本次任务已取消')
        this.loadData()
      }.bind(this)).catch(function (error) {
        if (error && error !== 'cancel' && error !== 'close') this.$message.error(error.message)
      }.bind(this))
    },
    toggleVoice: function () {
      this.voiceEnabled = !this.voiceEnabled
      window.localStorage.setItem('smart_medbox_voice', this.voiceEnabled ? 'on' : 'off')
      if (this.voiceEnabled) {
        this.speak('语音提醒已开启')
        window.dispatchEvent(new Event('medbox-reminder-refresh'))
      } else if (window.speechSynthesis) {
        window.speechSynthesis.cancel()
      }
    },
    speak: function (text) {
      if (!this.voiceEnabled || !window.speechSynthesis || !window.SpeechSynthesisUtterance) return
      var utterance = new window.SpeechSynthesisUtterance(text)
      utterance.lang = 'zh-CN'
      utterance.rate = 0.88
      window.speechSynthesis.speak(utterance)
    },
    priorityValue: function (priority) {
      return { urgent: 4, high: 3, medium: 2, normal: 1, low: 0, '紧急': 4, '高': 3, '中': 2, '普通': 1 }[priority] || Number(priority) || 1
    },
    priorityClass: function (priority) {
      var value = this.priorityValue(priority)
      return value >= 4 ? 'urgent' : value >= 3 ? 'high' : value >= 2 ? 'medium' : 'normal'
    },
    alertTitle: function (type) {
      return { missed: '漏服提醒', expiry: '药品即将过期', plan_end: '计划即将结束', plan_ending: '计划即将结束' }[type] || '用药提醒'
    },
    alertDetail: function (alert) {
      if (alert.message || alert.content) return alert.message || alert.content
      var detail = alert.detail || {}
      if (typeof detail === 'string') return detail
      var name = detail.medicineName || detail.medicine_name || '用药计划'
      if (alert.type === 'missed') return name + ' 未在计划时间内确认'
      if (alert.type === 'expiry') return name + ' 有效期：' + (detail.expiryDate || detail.expiry_date || '-')
      if (alert.type === 'plan_ending' || alert.type === 'plan_end') return name + ' 结束日期：' + (detail.endDate || detail.end_date || '-')
      return name
    },
    alertKey: function (alert, index) {
      var detail = alert.detail && typeof alert.detail === 'object' ? alert.detail : {}
      return [
        alert.type || '',
        detail.id || alert.id || '',
        detail.medicineName || detail.medicine_name || '',
        detail.specification || '',
        detail.expiryDate || detail.expiry_date || detail.endDate || detail.end_date || '',
        index
      ].join('|')
    },
    showAlert: function (alert) {
      this.$alert(this.alertDetail(alert), alert.title || this.alertTitle(alert.type), {
        confirmButtonText: '知道了'
      })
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

.metric-value.success { color: #24755d; }
.metric-value.danger { color: #c2413a; }

.task-row {
  display: flex;
  align-items: center;
  gap: 18px;
  min-height: 108px;
  padding: 16px 4px;
  border-bottom: 1px solid #edf2ef;
}

.task-row:last-child {
  border-bottom: 0;
}

.time-column {
  flex: 0 0 72px;
  text-align: center;
}

.time-column strong,
.time-column span {
  display: block;
}

.time-column strong {
  color: #185844;
  font-size: 22px;
}

.time-column span {
  margin-top: 6px;
  color: #697a73;
  font-size: 12px;
}

.task-main {
  flex: 1;
  min-width: 0;
}

.task-name {
  display: flex;
  align-items: center;
  gap: 10px;
}

.task-name strong {
  overflow: hidden;
  font-size: 17px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.task-main p {
  margin: 8px 0 0;
  color: #697a73;
  font-size: 13px;
}

.task-main .confirmed {
  color: #24755d;
}

.task-actions {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
}

.take-button {
  min-width: 108px;
  min-height: 42px;
  font-size: 15px;
}

.cancel-button {
  color: #7b8984;
}

.empty-icon {
  color: #8cb9a7;
  font-size: 34px;
}

.alert-item {
  display: flex;
  align-items: center;
  width: 100%;
  min-height: 76px;
  padding: 10px 4px;
  border: 0;
  border-bottom: 1px solid #edf2ef;
  color: #20312b;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.alert-item:last-child {
  border-bottom: 0;
}

.priority-bar {
  width: 5px;
  height: 43px;
  margin-right: 12px;
  border-radius: 3px;
  background: #9eaaa5;
}

.priority-bar.urgent { background: #c2413a; }
.priority-bar.high { background: #d97706; }
.priority-bar.medium { background: #c89b2f; }
.priority-bar.normal { background: #4f8aae; }

.alert-content {
  flex: 1;
  min-width: 0;
}

.alert-content strong,
.alert-content small {
  display: block;
}

.alert-content small {
  overflow: hidden;
  margin-top: 5px;
  color: #697a73;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 620px) {
  .task-row {
    align-items: flex-start;
    flex-wrap: wrap;
    gap: 10px;
  }
  .time-column {
    flex-basis: 58px;
  }
  .task-actions {
    width: 100%;
    padding-left: 68px;
  }
  .take-button {
    flex: 1;
  }
}
</style>
