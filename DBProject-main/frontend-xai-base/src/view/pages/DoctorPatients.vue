<template>
  <div class="page">
    <div class="page-heading">
      <div>
        <h1>我的老人 / 患者</h1>
        <p>医生仅可只读查看当前用药计划、今日完成情况和周/月依从率。</p>
      </div>
      <el-button icon="el-icon-refresh" :loading="loading" @click="loadPatients">刷新</el-button>
    </div>

    <div class="doctor-layout">
      <el-card class="patient-list" shadow="never">
        <div slot="header" class="card-title">
          <span>已绑定老人</span>
          <el-tag size="small" type="success">{{ patients.length }} 人</el-tag>
        </div>
        <div v-if="!patients.length && !loading" class="empty-note">
          暂无已绑定老人，请先在“患者绑定”中建立双向确认关系。
        </div>
        <button
          v-for="patient in patients"
          :key="patientId(patient)"
          type="button"
          class="patient-item"
          :class="{ active: selectedId === patientId(patient) }"
          @click="selectPatient(patient)">
          <span class="patient-avatar">{{ (patient.name || patient.elderName || '老').slice(-1) }}</span>
          <span>
            <strong>{{ patient.name || patient.elderName || patient.elder_name || '老人' }}</strong>
            <small>{{ patient.phone || patient.elderPhone || patient.elder_phone || '' }}</small>
          </span>
          <i class="el-icon-arrow-right"></i>
        </button>
      </el-card>

      <div v-loading="detailLoading" class="patient-detail">
        <el-card v-if="!selectedId" shadow="never">
          <div class="empty-note">请选择一位老人查看详情</div>
        </el-card>

        <template v-else>
          <section class="metric-grid doctor-metrics">
            <div class="metric-card">
              <div class="metric-label">今日应服</div>
              <div class="metric-value">{{ overview.todayDue || (overview.dashboard && overview.dashboard.shouldTake) || summary.due || 0 }}</div>
            </div>
            <div class="metric-card">
              <div class="metric-label">今日已服</div>
              <div class="metric-value">{{ overview.todayTaken || (overview.dashboard && overview.dashboard.confirmed) || summary.taken || 0 }}</div>
            </div>
            <div class="metric-card">
              <div class="metric-label">周依从率</div>
              <div class="metric-value">{{ percent(summary.weekRate || summary.week_rate) }}</div>
            </div>
            <div class="metric-card">
              <div class="metric-label">月依从率</div>
              <div class="metric-value">{{ percent(summary.monthRate || summary.month_rate) }}</div>
            </div>
          </section>

          <el-card class="section-card" shadow="never">
            <div slot="header" class="card-title">
              <span><i class="el-icon-document-checked"></i> 当前用药计划（只读）</span>
              <el-tag size="mini" type="info">医生不可修改</el-tag>
            </div>
            <el-table :data="plans" stripe>
              <el-table-column label="药品" min-width="150">
                <template slot-scope="scope">
                  <strong>{{ scope.row.medicineName || scope.row.medicine_name }}</strong>
                  <div class="table-sub">{{ scope.row.specification || '-' }}</div>
                </template>
              </el-table-column>
              <el-table-column label="每次用量" prop="dose" min-width="100"></el-table-column>
              <el-table-column label="服药时间" min-width="140">
                <template slot-scope="scope">{{ planTimes(scope.row) }}</template>
              </el-table-column>
              <el-table-column label="周期" min-width="180">
                <template slot-scope="scope">{{ scope.row.startDate || scope.row.start_date }} 至 {{ scope.row.endDate || scope.row.end_date }}</template>
              </el-table-column>
              <el-table-column label="餐前/后" width="90">
                <template slot-scope="scope">{{ mealLabel(scope.row.mealTiming || scope.row.meal_timing) }}</template>
              </el-table-column>
            </el-table>
            <div v-if="!plans.length" class="empty-note">当前没有有效用药计划</div>
          </el-card>

          <div class="two-column">
            <el-card class="section-card" shadow="never">
              <div slot="header" class="card-title">
                <span><i class="el-icon-chat-dot-round"></i> 发送用药指导</span>
                <span class="muted small">最多 200 字</span>
              </div>
              <el-input
                v-model.trim="guidanceText"
                type="textarea"
                :rows="5"
                maxlength="200"
                show-word-limit
                placeholder="发送简明的文字用药指导；首版不支持在线开药、改剂量或远程诊断。">
              </el-input>
              <el-button class="guidance-button" type="primary" :loading="sending" @click="sendGuidance">发送指导</el-button>
            </el-card>

            <el-card class="section-card" shadow="never">
              <div slot="header" class="card-title">
                <span>历史指导</span>
              </div>
              <div v-if="!guidance.length" class="empty-note">尚未发送过指导</div>
              <div v-for="item in guidance" :key="item.id || item.createdAt" class="guidance-item">
                <p>{{ item.content || item.text }}</p>
                <small>{{ displayDateTime(item.createdAt || item.created_at) }}</small>
              </div>
            </el-card>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<script>
import { get, post } from '@/services/api'
import { displayDateTime, idOf, listFrom, percentText } from '@/utils/data'

export default {
  name: 'DoctorPatients',
  data: function () {
    return {
      patients: [],
      selectedId: '',
      overview: {},
      summary: {},
      plans: [],
      guidance: [],
      guidanceText: '',
      loading: false,
      detailLoading: false,
      sending: false
    }
  },
  created: function () {
    this.loadPatients()
  },
  methods: {
    patientId: function (patient) { return patient.id || patient.elderId || patient.elder_id || idOf(patient) },
    percent: percentText,
    displayDateTime: displayDateTime,
    loadPatients: function () {
      this.loading = true
      get('/doctor/patients').then(function (data) {
        this.patients = listFrom(data, ['patients', 'items'])
        if (this.patients.length && !this.selectedId) this.selectPatient(this.patients[0])
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.loading = false
      }.bind(this))
    },
    selectPatient: function (patient) {
      this.selectedId = this.patientId(patient)
      this.loadOverview()
    },
    loadOverview: function () {
      if (!this.selectedId) return
      this.detailLoading = true
      Promise.all([
        get('/doctor/patients/' + this.selectedId + '/overview'),
        get('/doctor/patients/' + this.selectedId + '/guidance')
      ]).then(function (results) {
        this.overview = results[0] || {}
        var week = this.overview.week || {}
        var month = this.overview.month || {}
        this.summary = {
          weekRate: week.adherenceRate || week.adherence_rate || 0,
          monthRate: month.adherenceRate || month.adherence_rate || 0,
          due: (this.overview.dashboard && this.overview.dashboard.shouldTake) || 0,
          taken: (this.overview.dashboard && this.overview.dashboard.confirmed) || 0
        }
        this.plans = listFrom(this.overview, ['currentPlans', 'plans', 'medicationPlans'])
        this.guidance = listFrom(results[1], ['guidance', 'items'])
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.detailLoading = false
      }.bind(this))
    },
    planTimes: function (row) {
      var times = row.times || row.medicationTimes || row.medication_times || []
      if (typeof times === 'string') return times
      return times.map(function (item) { return typeof item === 'string' ? item.slice(0, 5) : String(item.takeTime || item.time || item.medicationTime || '').slice(0, 5) }).join('、') || '-'
    },
    mealLabel: function (value) {
      return { before: '餐前', after: '餐后', '餐前': '餐前', '餐后': '餐后' }[value] || '-'
    },
    sendGuidance: function () {
      if (!this.guidanceText) {
        this.$message.warning('请输入用药指导')
        return
      }
      if (this.guidanceText.length > 200) {
        this.$message.warning('用药指导不能超过200字')
        return
      }
      this.sending = true
      post('/doctor/patients/' + this.selectedId + '/guidance', { content: this.guidanceText })
        .then(function () {
          this.$message.success('用药指导已发送')
          this.guidanceText = ''
          return get('/doctor/patients/' + this.selectedId + '/guidance')
        }.bind(this))
        .then(function (data) {
          this.guidance = listFrom(data, ['guidance', 'items'])
        }.bind(this))
        .catch(function (error) { this.$message.error(error.message) }.bind(this))
        .finally(function () { this.sending = false }.bind(this))
    }
  }
}
</script>

<style scoped>
.doctor-layout {
  display: grid;
  grid-template-columns: 270px minmax(0, 1fr);
  gap: 18px;
}

.patient-list {
  align-self: start;
}

.patient-item {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  min-height: 68px;
  padding: 10px 8px;
  border: 0;
  border-bottom: 1px solid #edf2ef;
  border-radius: 8px;
  color: #20312b;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.patient-item.active {
  color: #185844;
  background: #eaf5f0;
}

.patient-item > span:nth-child(2) {
  flex: 1;
  min-width: 0;
}

.patient-item strong,
.patient-item small {
  display: block;
}

.patient-item small {
  margin-top: 4px;
  color: #697a73;
}

.patient-avatar {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 38px;
  height: 38px;
  border-radius: 50%;
  color: #185844;
  background: #dcefe7;
  font-weight: 800;
}

.doctor-metrics {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.doctor-metrics .metric-value {
  font-size: 25px;
}

.table-sub,
.small {
  color: #697a73;
  font-size: 12px;
}

.guidance-button {
  width: 100%;
  margin-top: 14px;
}

.guidance-item {
  padding: 10px 0;
  border-bottom: 1px solid #edf2ef;
}

.guidance-item:last-child {
  border-bottom: 0;
}

.guidance-item p {
  margin: 0 0 8px;
  line-height: 1.7;
}

.guidance-item small {
  color: #697a73;
}

@media (max-width: 900px) {
  .doctor-layout {
    grid-template-columns: 1fr;
  }
  .patient-list {
    max-height: 330px;
    overflow: auto;
  }
}
</style>
