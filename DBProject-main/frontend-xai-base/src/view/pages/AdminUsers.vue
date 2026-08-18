<template>
  <div class="page">
    <div class="page-heading">
      <div>
        <h1>用户与医生审核</h1>
        <p>维护老人、子女和医生账号状态，并审核医生提交的执业信息。</p>
      </div>
    </div>

    <el-tabs v-model="activeTab" type="card">
      <el-tab-pane label="账号管理" name="users">
        <el-card class="section-card" shadow="never">
          <div class="toolbar">
            <el-input v-model.trim="filters.keyword" clearable placeholder="姓名或手机号" @keyup.enter.native="loadUsers"></el-input>
            <el-select v-model="filters.role" clearable placeholder="角色">
              <el-option label="老人 / 患者" value="elder"></el-option>
              <el-option label="子女 / 监护人" value="child"></el-option>
              <el-option label="社区医生" value="doctor"></el-option>
            </el-select>
            <el-select v-model="filters.status" clearable placeholder="账号状态">
              <el-option label="正常" value="active"></el-option>
              <el-option label="停用" value="disabled"></el-option>
            </el-select>
            <el-button type="primary" icon="el-icon-search" @click="loadUsers">查询</el-button>
            <el-button @click="resetFilters">重置</el-button>
          </div>

          <el-table v-loading="userLoading" :data="users" stripe>
            <el-table-column label="用户" min-width="150">
              <template slot-scope="scope">
                <strong>{{ scope.row.name || scope.row.realName || '-' }}</strong>
                <div class="table-sub">{{ scope.row.phone }}</div>
              </template>
            </el-table-column>
            <el-table-column label="身份" width="120">
              <template slot-scope="scope">{{ roleText(scope.row.role || scope.row.roleCode) }}</template>
            </el-table-column>
            <el-table-column label="邮箱" prop="email" min-width="180"></el-table-column>
            <el-table-column label="注册时间" min-width="150">
              <template slot-scope="scope">{{ displayDateTime(scope.row.createdAt || scope.row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="90">
              <template slot-scope="scope">
                <el-tag size="mini" :type="isActive(scope.row.status) ? 'success' : 'info'">{{ isActive(scope.row.status) ? '正常' : '停用' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="110">
              <template slot-scope="scope">
                <el-button v-if="normalizeRole(scope.row.role) !== 'admin'" type="text" :class="{ 'danger-text': isActive(scope.row.status) }" @click="changeUserStatus(scope.row)">
                  {{ isActive(scope.row.status) ? '停用账号' : '恢复账号' }}
                </el-button>
              </template>
            </el-table-column>
          </el-table>
          <div v-if="!userLoading && !users.length" class="empty-note">未找到用户</div>
        </el-card>
      </el-tab-pane>

      <el-tab-pane name="doctors">
        <span slot="label">医生审核 <el-badge v-if="pendingCount" :value="pendingCount"></el-badge></span>
        <el-card class="section-card" shadow="never">
          <div class="toolbar">
            <el-radio-group v-model="doctorStatus" size="small" @change="loadDoctors">
              <el-radio-button label="">全部</el-radio-button>
              <el-radio-button label="pending">待审核</el-radio-button>
              <el-radio-button label="approved">已通过</el-radio-button>
              <el-radio-button label="rejected">已拒绝</el-radio-button>
            </el-radio-group>
            <el-button icon="el-icon-refresh" :loading="doctorLoading" @click="loadDoctors">刷新</el-button>
          </div>

          <el-table v-loading="doctorLoading" :data="doctors" stripe>
            <el-table-column label="医生" min-width="140">
              <template slot-scope="scope">
                <strong>{{ doctorValue(scope.row, 'name') }}</strong>
                <div class="table-sub">{{ doctorValue(scope.row, 'phone') }}</div>
              </template>
            </el-table-column>
            <el-table-column label="执业证号" min-width="140">
              <template slot-scope="scope">{{ doctorValue(scope.row, 'licenseNo', 'license_no') || '-' }}</template>
            </el-table-column>
            <el-table-column label="执业机构" min-width="160">
              <template slot-scope="scope">{{ doctorValue(scope.row, 'institution') || '-' }}</template>
            </el-table-column>
            <el-table-column label="专业 / 职称" min-width="130">
              <template slot-scope="scope">{{ doctorValue(scope.row, 'specialty') || '-' }}</template>
            </el-table-column>
            <el-table-column label="执业说明" min-width="180" show-overflow-tooltip>
              <template slot-scope="scope">{{ doctorValue(scope.row, 'practiceInfo', 'practice_info') || '-' }}</template>
            </el-table-column>
            <el-table-column label="资质材料" width="125">
              <template slot-scope="scope"><el-button type="text" @click="openCredential(scope.row)">查看原件 / OCR</el-button></template>
            </el-table-column>
            <el-table-column label="审核状态" width="100">
              <template slot-scope="scope">
                <el-tag size="mini" :type="auditType(auditStatus(scope.row))">{{ auditText(auditStatus(scope.row)) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="160">
              <template slot-scope="scope">
                <el-button v-if="auditStatus(scope.row) !== 'approved'" type="text" @click="openAudit(scope.row, true)">通过</el-button>
                <el-button v-if="auditStatus(scope.row) !== 'rejected'" type="text" class="danger-text" @click="openAudit(scope.row, false)">拒绝</el-button>
              </template>
            </el-table-column>
          </el-table>
          <div v-if="!doctorLoading && !doctors.length" class="empty-note">暂无医生审核记录</div>
        </el-card>
      </el-tab-pane>
    </el-tabs>

    <el-dialog :title="auditApproved ? '通过医生认证' : '拒绝医生认证'" :visible.sync="auditVisible" width="480px">
      <p>医生：<strong>{{ auditDoctor ? doctorValue(auditDoctor, 'name') : '' }}</strong></p>
      <div v-if="auditDoctor" class="audit-profile">
        <p><span>执业证号</span>{{ doctorValue(auditDoctor, 'licenseNo', 'license_no') || '-' }}</p>
        <p><span>执业机构</span>{{ doctorValue(auditDoctor, 'institution') || '-' }}</p>
        <p><span>专业 / 职称</span>{{ doctorValue(auditDoctor, 'specialty') || '-' }}</p>
        <p><span>执业说明</span>{{ doctorValue(auditDoctor, 'practiceInfo', 'practice_info') || '-' }}</p>
        <p><span>OCR 证号</span>{{ doctorValue(auditDoctor, 'ocrLicenseNo', 'ocr_license_no') || '未自动提取' }}</p>
        <p><span>OCR 机构</span>{{ doctorValue(auditDoctor, 'ocrInstitution', 'ocr_institution') || '未自动提取' }}</p>
        <el-button size="small" icon="el-icon-picture-outline" @click="openCredential(auditDoctor)">查看资质原件与完整识别文本</el-button>
      </div>
      <el-input
        v-model.trim="auditRemark"
        type="textarea"
        :rows="4"
        maxlength="200"
        show-word-limit
        :placeholder="auditApproved ? '可填写审核备注（选填）' : '请填写拒绝原因'">
      </el-input>
      <span slot="footer">
        <el-button @click="auditVisible = false">取消</el-button>
        <el-button :type="auditApproved ? 'primary' : 'danger'" :loading="auditing" @click="submitAudit">确认</el-button>
      </span>
    </el-dialog>
    <el-dialog title="医生资质核验" :visible.sync="credentialVisible" width="720px">
      <img v-if="credentialUrl" :src="credentialUrl" class="credential-image" alt="医生资质原件">
      <h4>OCR 识别文字</h4>
      <pre class="ocr-text">{{ credentialDoctor ? doctorValue(credentialDoctor, 'ocrText', 'ocr_text') || '未识别到文字' : '' }}</pre>
    </el-dialog>
  </div>
</template>

<script>
import { get, patch, post } from '@/services/api'
import { displayDateTime, idOf, listFrom } from '@/utils/data'
import { normalizeRole, roleLabel } from '@/utils/session'

export default {
  name: 'AdminUsers',
  data: function () {
    return {
      activeTab: 'users',
      users: [],
      doctors: [],
      filters: { keyword: '', role: '', status: '' },
      doctorStatus: '',
      userLoading: false,
      doctorLoading: false,
      auditVisible: false,
      auditApproved: true,
      auditDoctor: null,
      auditRemark: '',
      auditing: false,
      credentialVisible: false,
      credentialDoctor: null,
      credentialUrl: ''
    }
  },
  computed: {
    pendingCount: function () {
      return this.doctors.filter(function (item) { return this.auditStatus(item) === 'pending' }.bind(this)).length
    }
  },
  created: function () {
    this.loadUsers()
    this.loadDoctors()
  },
  methods: {
    openCredential: function (doctor) {
      var userId = doctor.userId || doctor.user_id || idOf(doctor)
      this.credentialDoctor = doctor
      this.credentialUrl = '/api/admin/doctors/' + userId + '/credential'
      this.credentialVisible = true
    },
    displayDateTime: displayDateTime,
    normalizeRole: normalizeRole,
    roleText: function (role) { return roleLabel(normalizeRole(role)) },
    isActive: function (status) {
      return ['active', 'normal', 'enabled', '正常', 1, true, undefined, null].indexOf(status) !== -1
    },
    loadUsers: function () {
      this.userLoading = true
      get('/admin/users', {
        search: this.filters.keyword,
        role: this.filters.role,
        status: this.filters.status,
        pageSize: 200
      }).then(function (data) {
        this.users = listFrom(data, ['users', 'items']).filter(function (item) {
          return normalizeRole(item.role || item.roleCode) !== 'admin'
        })
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.userLoading = false
      }.bind(this))
    },
    resetFilters: function () {
      this.filters = { keyword: '', role: '', status: '' }
      this.loadUsers()
    },
    changeUserStatus: function (user) {
      var next = this.isActive(user.status) ? 'disabled' : 'active'
      var text = next === 'disabled' ? '停用' : '恢复'
      this.$confirm('确认' + text + '账号“' + (user.name || user.phone) + '”？', text + '账号', { type: 'warning' })
        .then(function () { return patch('/admin/users/' + idOf(user) + '/status', { status: next }) })
        .then(function () {
          this.$message.success('账号已' + text)
          this.loadUsers()
        }.bind(this))
        .catch(function (error) {
          if (error && error !== 'cancel' && error !== 'close') this.$message.error(error.message)
        }.bind(this))
    },
    loadDoctors: function () {
      this.doctorLoading = true
      get('/admin/doctors', { auditStatus: this.doctorStatus, pageSize: 200 }).then(function (data) {
        this.doctors = listFrom(data, ['doctors', 'items'])
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.doctorLoading = false
      }.bind(this))
    },
    doctorProfile: function (doctor) {
      return doctor.doctorProfile || doctor.doctor_profile || doctor.profile || {}
    },
    doctorValue: function (doctor, first, second) {
      var profile = this.doctorProfile(doctor)
      return doctor[first] || doctor[second] || profile[first] || profile[second] || ''
    },
    auditStatus: function (doctor) {
      var status = this.doctorValue(doctor, 'auditStatus', 'audit_status') || 'pending'
      return { '待审核': 'pending', '已通过': 'approved', '已拒绝': 'rejected' }[status] || status
    },
    auditText: function (status) {
      return { pending: '待审核', approved: '已通过', rejected: '已拒绝' }[status] || status
    },
    auditType: function (status) {
      return { pending: 'warning', approved: 'success', rejected: 'danger' }[status] || 'info'
    },
    openAudit: function (doctor, approved) {
      this.auditDoctor = doctor
      this.auditApproved = approved
      this.auditRemark = ''
      this.auditVisible = true
    },
    submitAudit: function () {
      if (!this.auditApproved && !this.auditRemark) {
        this.$message.warning('请填写拒绝原因')
        return
      }
      var userId = this.auditDoctor.userId || this.auditDoctor.user_id || idOf(this.auditDoctor)
      this.auditing = true
      post('/admin/doctors/' + userId + '/audit', {
        auditStatus: this.auditApproved ? 'approved' : 'rejected',
        auditReason: this.auditRemark
      }).then(function () {
        this.$message.success(this.auditApproved ? '医生认证已通过' : '医生认证已拒绝')
        this.auditVisible = false
        this.loadDoctors()
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.auditing = false
      }.bind(this))
    }
  }
}
</script>

<style scoped>
.table-sub {
  margin-top: 5px;
  color: #697a73;
  font-size: 12px;
}

.danger-text {
  color: #c2413a;
}

.audit-profile {
  margin: 12px 0 16px;
  padding: 10px 14px;
  border-radius: 8px;
  background: #f4f8f6;
}

.audit-profile p {
  display: flex;
  margin: 6px 0;
  line-height: 1.6;
}

.audit-profile span {
  flex: 0 0 90px;
  color: #697a73;
}
.credential-image { display: block; max-width: 100%; max-height: 480px; margin: 0 auto 16px; border-radius: 8px; }
.ocr-text { max-height: 220px; overflow: auto; padding: 12px; white-space: pre-wrap; line-height: 1.7; background: #f4f8f6; border-radius: 8px; }
</style>
