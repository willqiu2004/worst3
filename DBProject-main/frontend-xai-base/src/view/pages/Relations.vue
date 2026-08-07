<template>
  <div class="page">
    <div class="page-heading">
      <div>
        <h1>{{ pageTitle }}</h1>
        <p>{{ pageDescription }}</p>
      </div>
      <el-button type="primary" icon="el-icon-plus" @click="requestVisible = true">{{ user.role === 'elder' ? '绑定医生' : '发起绑定' }}</el-button>
    </div>

    <el-tabs v-model="activeTab" type="card">
      <el-tab-pane v-if="showFamily" label="家庭关系" name="family">
        <el-card class="section-card" shadow="never">
          <div slot="header" class="card-title">
            <span>家人绑定</span>
            <span class="muted small">一位老人可绑定多名子女，一名子女也可绑定多位老人</span>
          </div>
          <el-table v-loading="loading" :data="familyRelations" stripe>
            <el-table-column :label="user.role === 'elder' ? '子女 / 监护人' : '老人 / 患者'" min-width="150">
              <template slot-scope="scope">
                <strong>{{ counterpart(scope.row, 'family').name }}</strong>
                <div class="table-sub">{{ counterpart(scope.row, 'family').phone }}</div>
              </template>
            </el-table-column>
            <el-table-column label="申请时间" min-width="150">
              <template slot-scope="scope">{{ displayDateTime(scope.row.createdAt || scope.row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template slot-scope="scope"><el-tag size="mini" :type="relationStatusType(scope.row.status)">{{ relationStatusText(scope.row.status) }}</el-tag></template>
            </el-table-column>
            <el-table-column label="操作" width="250">
              <template slot-scope="scope">
                <template v-if="canRespondFamily(scope.row)">
                  <el-button type="text" @click="respondFamily(scope.row, true)">同意</el-button>
                  <el-button type="text" class="danger-text" @click="respondFamily(scope.row, false)">拒绝</el-button>
                </template>
                <el-button v-if="canCare(scope.row)" type="text" @click="openCare(scope.row)">发送关怀</el-button>
                <el-button v-if="canCancelRelation(scope.row)" type="text" @click="cancelFamily(scope.row)">解除 / 撤回</el-button>
              </template>
            </el-table-column>
          </el-table>
          <div v-if="!loading && !familyRelations.length" class="empty-note">暂无家庭绑定关系</div>
        </el-card>
      </el-tab-pane>

      <el-tab-pane v-if="showDoctor" label="医生关系" name="doctor">
        <el-card class="section-card" shadow="never">
          <div slot="header" class="card-title">
            <span>医生与老人双向确认</span>
            <span class="muted small">只有审核通过的医生可以建立关系</span>
          </div>
          <el-table v-loading="loading" :data="doctorRelations" stripe>
            <el-table-column :label="user.role === 'doctor' ? '老人 / 患者' : '社区医生'" min-width="160">
              <template slot-scope="scope">
                <strong>{{ counterpart(scope.row, 'doctor').name }}</strong>
                <div class="table-sub">{{ counterpart(scope.row, 'doctor').phone }}</div>
              </template>
            </el-table-column>
            <el-table-column v-if="user.role !== 'doctor'" label="执业机构" min-width="150">
              <template slot-scope="scope">{{ counterpart(scope.row, 'doctor').institution || '-' }}</template>
            </el-table-column>
            <el-table-column label="确认状态" width="130">
              <template slot-scope="scope"><el-tag size="mini" :type="relationStatusType(scope.row.status)">{{ relationStatusText(scope.row.status) }}</el-tag></template>
            </el-table-column>
            <el-table-column label="操作" width="220">
              <template slot-scope="scope">
                <template v-if="canRespondDoctor(scope.row)">
                  <el-button type="text" @click="respondDoctor(scope.row, 'confirm')">确认绑定</el-button>
                  <el-button type="text" class="danger-text" @click="respondDoctor(scope.row, 'reject')">拒绝</el-button>
                </template>
                <el-button v-if="canCancelRelation(scope.row)" type="text" @click="cancelDoctor(scope.row)">解除 / 撤回</el-button>
              </template>
            </el-table-column>
          </el-table>
          <div v-if="!loading && !doctorRelations.length" class="empty-note">暂无医生绑定关系</div>
        </el-card>
      </el-tab-pane>
    </el-tabs>

    <el-dialog title="发起绑定" :visible.sync="requestVisible" width="480px" :close-on-click-modal="false">
      <el-form ref="requestForm" :model="requestForm" :rules="requestRules" label-position="top">
        <el-form-item :label="requestLabel" prop="phone">
          <el-input v-model.trim="requestForm.phone" maxlength="11" placeholder="请输入对方注册手机号"></el-input>
        </el-form-item>
        <el-alert :title="requestHint" type="info" :closable="false" show-icon></el-alert>
      </el-form>
      <span slot="footer">
        <el-button @click="requestVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitRequest">发送申请</el-button>
      </span>
    </el-dialog>

    <el-dialog title="发送关怀提醒" :visible.sync="careVisible" width="480px">
      <el-input v-model.trim="careContent" type="textarea" :rows="4" maxlength="200" show-word-limit placeholder="例如：记得按时吃药，吃完告诉我哦。"></el-input>
      <span slot="footer">
        <el-button @click="careVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="sendCare">发送</el-button>
      </span>
    </el-dialog>
  </div>
</template>

<script>
import { get, post } from '@/services/api'
import { displayDateTime, idOf, listFrom } from '@/utils/data'
import { getCurrentUser } from '@/utils/session'

export default {
  name: 'Relations',
  data: function () {
    return {
      user: getCurrentUser() || {},
      activeTab: '',
      familyRelations: [],
      doctorRelations: [],
      loading: false,
      submitting: false,
      requestVisible: false,
      requestForm: { type: 'family', phone: '' },
      careVisible: false,
      careContent: '',
      careRelation: null,
      requestRules: {
        phone: [
          { required: true, message: '请输入手机号', trigger: 'blur' },
          { pattern: /^1\d{10}$/, message: '请输入11位手机号', trigger: 'blur' }
        ]
      }
    }
  },
  computed: {
    showFamily: function () { return ['elder', 'child'].indexOf(this.user.role) !== -1 },
    showDoctor: function () { return ['elder', 'doctor'].indexOf(this.user.role) !== -1 },
    pageTitle: function () {
      if (this.user.role === 'child') return '家庭绑定与远程关怀'
      if (this.user.role === 'doctor') return '患者绑定'
      return '家人与医生'
    },
    pageDescription: function () {
      if (this.user.role === 'child') return '通过老人注册手机号发起申请，需老人同意后才能查看与代录。'
      if (this.user.role === 'doctor') return '医生审核通过后，与老人完成双向确认才能查看用药数据。'
      return '确认家人和社区医生的绑定申请，建立安全的协同守护关系。'
    },
    requestLabel: function () {
      if (this.requestForm.type === 'family') return this.user.role === 'child' ? '老人手机号' : '子女 / 监护人手机号'
      return this.user.role === 'doctor' ? '老人手机号' : '医生手机号'
    },
    requestHint: function () {
      return this.requestForm.type === 'family'
        ? '申请发送后，必须由老人本人同意才能建立家庭关系。'
        : '医生需已通过管理员审核，且双方确认后关系才会生效。'
    }
  },
  created: function () {
    this.activeTab = this.showFamily ? 'family' : 'doctor'
    this.requestForm.type = this.user.role === 'child' ? 'family' : 'doctor'
    this.loadRelations()
  },
  methods: {
    displayDateTime: displayDateTime,
    loadRelations: function () {
      this.loading = true
      var requests = []
      if (this.showFamily) requests.push(get('/family/relations').then(function (data) {
        this.familyRelations = listFrom(data, ['relations', 'items'])
      }.bind(this)))
      if (this.showDoctor) requests.push(get('/doctor-relations').then(function (data) {
        this.doctorRelations = listFrom(data, ['relations', 'items'])
      }.bind(this)))
      Promise.all(requests).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.loading = false
      }.bind(this))
    },
    counterpart: function (row, type) {
      if (type === 'family') {
        var person = this.user.role === 'elder' ? (row.child || row.guardian || {}) : (row.elder || row.patient || {})
        return {
          name: person.name || (this.user.role === 'elder' ? (row.childName || row.child_name) : (row.elderName || row.elder_name)) || '用户',
          phone: person.phone || (this.user.role === 'elder' ? (row.childPhone || row.child_phone) : (row.elderPhone || row.elder_phone)) || ''
        }
      }
      var target = this.user.role === 'doctor' ? (row.elder || row.patient || {}) : (row.doctor || {})
      return {
        name: target.name || (this.user.role === 'doctor' ? (row.elderName || row.elder_name) : (row.doctorName || row.doctor_name)) || '用户',
        phone: target.phone || (this.user.role === 'doctor' ? (row.elderPhone || row.elder_phone) : (row.doctorPhone || row.doctor_phone)) || '',
        institution: target.institution || row.institution || row.doctorInstitution
      }
    },
    normalizeStatus: function (status) {
      var map = { '待确认': 'pending', '已同意': 'active', '已绑定': 'active', '已拒绝': 'rejected', '已取消': 'cancelled', accepted: 'active', confirmed: 'active' }
      return map[status] || status || 'pending'
    },
    relationStatusText: function (status) {
      return { pending: '待确认', active: '已绑定', rejected: '已拒绝', cancelled: '已取消' }[this.normalizeStatus(status)] || status
    },
    relationStatusType: function (status) {
      return { pending: 'warning', active: 'success', rejected: 'danger', cancelled: 'info' }[this.normalizeStatus(status)] || 'info'
    },
    canRespondFamily: function (row) {
      if (typeof row.canRespond === 'boolean') return row.canRespond
      return this.user.role === 'elder' && this.normalizeStatus(row.status) === 'pending'
    },
    canRespondDoctor: function (row) {
      if (typeof row.canRespond === 'boolean') return row.canRespond
      if (this.normalizeStatus(row.status) !== 'pending') return false
      return this.user.role === 'doctor' ? !Boolean(row.doctorConfirmed || row.doctor_confirmed) : !Boolean(row.elderConfirmed || row.elder_confirmed)
    },
    canCare: function (row) {
      return this.user.role === 'child' && this.normalizeStatus(row.status) === 'active'
    },
    canCancelRelation: function (row) {
      return ['pending', 'active'].indexOf(this.normalizeStatus(row.status)) !== -1
    },
    submitRequest: function () {
      this.$refs.requestForm.validate(function (valid) {
        if (!valid) return
        this.submitting = true
        var request
        if (this.requestForm.type === 'family') {
          request = post('/family/requests', {
            elderPhone: this.user.role === 'child' ? this.requestForm.phone : undefined,
            childPhone: this.user.role === 'elder' ? this.requestForm.phone : undefined,
            phone: this.requestForm.phone
          })
        } else {
          request = post('/doctor-relations', {
            elderPhone: this.user.role === 'doctor' ? this.requestForm.phone : undefined,
            doctorPhone: this.user.role === 'elder' ? this.requestForm.phone : undefined,
            phone: this.requestForm.phone
          })
        }
        request.then(function () {
          this.$message.success('绑定申请已发送')
          this.requestVisible = false
          this.requestForm.phone = ''
          this.loadRelations()
        }.bind(this)).catch(function (error) {
          this.$message.error(error.message)
        }.bind(this)).finally(function () {
          this.submitting = false
        }.bind(this))
      }.bind(this))
    },
    respondFamily: function (row, accepted) {
      post('/family/relations/' + idOf(row) + '/respond', { action: accepted ? 'accept' : 'reject' })
        .then(function () {
          this.$message.success(accepted ? '已同意家庭绑定' : '已拒绝申请')
          this.loadRelations()
        }.bind(this))
        .catch(function (error) { this.$message.error(error.message) }.bind(this))
    },
    cancelFamily: function (row) {
      this.confirmCancel('家庭关系').then(function () {
        return post('/family/relations/' + idOf(row) + '/cancel')
      }).then(function () {
        this.$message.success('关系已解除或申请已撤回')
        this.loadRelations()
      }.bind(this)).catch(this.handleCancelError)
    },
    respondDoctor: function (row, action) {
      post('/doctor-relations/' + idOf(row) + '/' + action)
        .then(function () {
          this.$message.success(action === 'confirm' ? '已确认医生关系' : '已拒绝申请')
          this.loadRelations()
        }.bind(this))
        .catch(function (error) { this.$message.error(error.message) }.bind(this))
    },
    cancelDoctor: function (row) {
      this.confirmCancel('医生关系').then(function () {
        return post('/doctor-relations/' + idOf(row) + '/cancel')
      }).then(function () {
        this.$message.success('关系已解除或申请已撤回')
        this.loadRelations()
      }.bind(this)).catch(this.handleCancelError)
    },
    confirmCancel: function (name) {
      return this.$confirm('确认解除已生效的' + name + '，或撤回待确认申请？', '解除 / 撤回', { type: 'warning' })
    },
    handleCancelError: function (error) {
      if (error && error !== 'cancel' && error !== 'close') this.$message.error(error.message)
    },
    openCare: function (row) {
      this.careRelation = row
      this.careContent = ''
      this.careVisible = true
    },
    sendCare: function () {
      if (!this.careContent) {
        this.$message.warning('请输入关怀内容')
        return
      }
      var elder = this.counterpart(this.careRelation, 'family')
      this.submitting = true
      post('/care', {
        elderId: (this.careRelation.elder && this.careRelation.elder.id) || this.careRelation.elderId || this.careRelation.elder_id,
        content: this.careContent
      }).then(function () {
        this.$message.success('关怀提醒已发送给' + elder.name)
        this.careVisible = false
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.submitting = false
      }.bind(this))
    }
  }
}
</script>

<style scoped>
.small {
  font-size: 12px;
  font-weight: 400;
}

.table-sub {
  margin-top: 5px;
  color: #697a73;
  font-size: 12px;
}

.danger-text {
  color: #c2413a;
}
</style>
