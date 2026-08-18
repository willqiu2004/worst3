<template>
  <div class="page profile-page">
    <el-alert
      v-if="forcePassword"
      class="force-alert"
      title="为保障账号安全，请先修改密码"
      description="初始密码只能用于首次登录。修改成功后才能继续使用其他功能。"
      type="warning"
      show-icon
      :closable="false">
    </el-alert>

    <div class="page-heading">
      <div>
        <h1>个人资料</h1>
        <p>查看注册身份资料；注册后仅邮箱可以修改。</p>
      </div>
      <el-button icon="el-icon-lock" @click="passwordVisible = true">修改密码</el-button>
    </div>

    <div class="profile-layout">
      <el-card class="profile-summary" shadow="never">
        <div class="large-avatar">{{ String(form.name || form.phone || '用').slice(-1) }}</div>
        <h2>{{ form.name || '未填写姓名' }}</h2>
        <el-tag type="success">{{ roleName }}</el-tag>
        <p>{{ form.phone }}</p>
        <template v-if="user.role === 'doctor'">
          <el-divider></el-divider>
          <div class="audit-row">
            <span>认证状态</span>
            <el-tag size="mini" :type="auditType">{{ auditText }}</el-tag>
          </div>
          <p v-if="form.auditReason" class="audit-reason">审核说明：{{ form.auditReason }}</p>
          <p class="doctor-note">执业信息由管理员审核，审核结果决定是否可以绑定老人。</p>
        </template>
      </el-card>

      <el-card shadow="never" v-loading="loading">
        <div slot="header" class="card-title">
          <span>资料信息</span>
          <span class="muted small">姓名、性别、年龄、手机号及身份资料注册后不可修改</span>
        </div>
        <el-form ref="profileForm" :model="form" :rules="rules" label-width="100px">
          <div class="form-grid">
            <el-form-item label="手机号">
              <el-input v-model="form.phone" disabled></el-input>
            </el-form-item>
            <el-form-item label="姓名" prop="name">
              <el-input v-model="form.name" disabled></el-input>
            </el-form-item>
            <el-form-item label="性别">
              <el-select v-model="form.gender" class="full-width" disabled>
                <el-option label="男" value="male"></el-option>
                <el-option label="女" value="female"></el-option>
                <el-option label="其他 / 不便说明" value="unknown"></el-option>
              </el-select>
            </el-form-item>
            <el-form-item label="年龄">
              <el-input-number v-model="form.age" :min="1" :max="120" controls-position="right" disabled></el-input-number>
            </el-form-item>
            <el-form-item label="邮箱" prop="email">
              <el-input v-model.trim="form.email" maxlength="80"></el-input>
            </el-form-item>
            <el-form-item label="紧急联系人" prop="emergencyContact">
              <el-input v-model="form.emergencyContact" disabled></el-input>
            </el-form-item>
          </div>
          <template v-if="user.role === 'doctor'">
            <el-divider content-position="left">执业信息</el-divider>
            <el-alert
              title="执业信息已锁定"
              description="执业证号、机构、专业及执业说明属于注册认证资料，注册后不可自行修改。如确需更正，请联系管理员线下核验。"
              type="info"
              :closable="false"
              show-icon>
            </el-alert>
            <div class="form-grid">
              <el-form-item label="执业证号" prop="licenseNumber">
                <el-input v-model="form.licenseNumber" disabled></el-input>
              </el-form-item>
              <el-form-item label="执业机构" prop="institution">
                <el-input v-model="form.institution" disabled></el-input>
              </el-form-item>
            </div>
            <el-form-item label="专业 / 职称">
              <el-input v-model="form.specialty" disabled></el-input>
            </el-form-item>
            <el-form-item label="执业说明">
              <el-input v-model="form.practiceInfo" type="textarea" :rows="3" disabled></el-input>
            </el-form-item>
          </template>
          <el-form-item>
            <el-button type="primary" :loading="saving" @click="save">保存邮箱</el-button>
          </el-form-item>
        </el-form>
      </el-card>
    </div>

    <el-dialog
      :title="forcePassword ? '首次登录必须修改密码' : '修改密码'"
      :visible.sync="passwordVisible"
      width="440px"
      :show-close="!forcePassword"
      :close-on-click-modal="false"
      :close-on-press-escape="!forcePassword"
      @closed="resetPasswordForm">
      <el-form label-position="top">
        <el-form-item label="当前密码">
          <el-input v-model="passwordForm.currentPassword" type="password" show-password autocomplete="current-password"></el-input>
        </el-form-item>
        <el-form-item label="新密码">
          <el-input v-model="passwordForm.newPassword" type="password" show-password autocomplete="new-password" placeholder="至少6位"></el-input>
        </el-form-item>
        <el-form-item label="确认新密码">
          <el-input v-model="passwordForm.confirmPassword" type="password" show-password autocomplete="new-password"></el-input>
        </el-form-item>
      </el-form>
      <span slot="footer">
        <el-button v-if="!forcePassword" @click="passwordVisible = false">取消</el-button>
        <el-button type="primary" :loading="changingPassword" @click="changePassword">确认修改</el-button>
      </span>
    </el-dialog>
  </div>
</template>

<script>
import { get, patch, post } from '@/services/api'
import { getCurrentUser, roleLabel, setCurrentUser } from '@/utils/session'

export default {
  name: 'Profile',
  data: function () {
    return {
      user: getCurrentUser() || {},
      form: {
        phone: '',
        name: '',
        gender: '',
        age: null,
        email: '',
        emergencyContact: '',
        licenseNumber: '',
        institution: '',
        specialty: '',
        practiceInfo: '',
        auditStatus: '',
        auditReason: ''
      },
      loading: false,
      saving: false,
      passwordVisible: false,
      changingPassword: false,
      passwordForm: {
        currentPassword: '',
        newPassword: '',
        confirmPassword: ''
      },
      rules: {
        email: [
          { required: true, message: '请输入邮箱', trigger: 'blur' },
          { type: 'email', message: '邮箱格式不正确', trigger: 'blur' }
        ]
      }
    }
  },
  computed: {
    roleName: function () { return roleLabel(this.user.role) },
    auditText: function () {
      return { approved: '已通过', pending: '待审核', rejected: '已拒绝', '已通过': '已通过', '待审核': '待审核', '已拒绝': '已拒绝' }[this.form.auditStatus] || '待审核'
    },
    auditType: function () {
      return { '已通过': 'success', '待审核': 'warning', '已拒绝': 'danger' }[this.auditText] || 'info'
    },
    forcePassword: function () {
      return this.$route.query.forcePassword === '1' || Boolean(this.user.mustChangePassword)
    }
  },
  created: function () {
    if (this.forcePassword) this.passwordVisible = true
    this.loadProfile()
  },
  methods: {
    loadProfile: function () {
      this.loading = true
      get('/auth/profile').then(function (data) {
        this.applyProfile(data)
        if (this.forcePassword) this.passwordVisible = true
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.loading = false
      }.bind(this))
    },
    save: function () {
      this.$refs.profileForm.validate(function (valid) {
        if (!valid) return
        var payload = {
          email: this.form.email
        }
        this.saving = true
        patch('/auth/profile', payload).then(function (data) {
          this.applyProfile(data || payload)
          this.$message.success('邮箱已保存')
        }.bind(this)).catch(function (error) {
          this.$message.error(error.message)
        }.bind(this)).finally(function () {
          this.saving = false
        }.bind(this))
      }.bind(this))
    },
    applyProfile: function (data) {
      data = data || {}
      var doctor = data.doctorProfile || data.doctor_profile || {}
      this.form = {
        phone: data.phone || this.form.phone || '',
        name: data.name || data.realName || this.form.name || '',
        gender: typeof data.gender === 'undefined' ? this.form.gender : (data.gender || ''),
        age: typeof data.age === 'undefined'
          ? this.form.age
          : (data.age === null ? null : Number(data.age)),
        email: typeof data.email === 'undefined' ? this.form.email : (data.email || ''),
        emergencyContact: typeof data.emergencyContact === 'undefined' && typeof data.emergency_contact === 'undefined'
          ? this.form.emergencyContact
          : (data.emergencyContact || data.emergency_contact || ''),
        licenseNumber: doctor.licenseNumber || doctor.licenseNo || doctor.license_no || data.licenseNumber || data.licenseNo || this.form.licenseNumber || '',
        institution: typeof doctor.institution === 'undefined' ? (data.institution || this.form.institution || '') : (doctor.institution || ''),
        specialty: typeof doctor.specialty === 'undefined' ? (data.specialty || this.form.specialty || '') : (doctor.specialty || ''),
        practiceInfo: doctor.practiceInfo || doctor.practice_info || data.practiceInfo || this.form.practiceInfo || '',
        auditStatus: doctor.auditStatus || doctor.audit_status || data.auditStatus || data.audit_status || this.form.auditStatus || '',
        auditReason: typeof doctor.auditReason === 'undefined' && typeof doctor.audit_reason === 'undefined'
          ? (data.auditReason || data.audit_reason || this.form.auditReason || '')
          : (doctor.auditReason || doctor.audit_reason || '')
      }
      this.user = setCurrentUser(Object.assign({}, this.user, data)) || this.user
    },
    changePassword: function () {
      if (!this.passwordForm.currentPassword) {
        this.$message.warning('请输入当前密码')
        return
      }
      if (!this.passwordForm.newPassword || this.passwordForm.newPassword.length < 6) {
        this.$message.warning('新密码至少6位')
        return
      }
      if (this.passwordForm.newPassword !== this.passwordForm.confirmPassword) {
        this.$message.warning('两次输入的新密码不一致')
        return
      }
      this.changingPassword = true
      post('/auth/change-password', {
        currentPassword: this.passwordForm.currentPassword,
        newPassword: this.passwordForm.newPassword
      }).then(function () {
        this.$message.success('密码已修改')
        this.user = setCurrentUser(Object.assign({}, this.user, {
          mustChangePassword: false,
          must_change_password: false
        })) || this.user
        this.passwordVisible = false
        if (this.$route.query.forcePassword === '1') this.$router.replace('/profile')
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.changingPassword = false
      }.bind(this))
    },
    resetPasswordForm: function () {
      this.passwordForm = { currentPassword: '', newPassword: '', confirmPassword: '' }
    }
  }
}
</script>

<style scoped>
.profile-layout {
  display: grid;
  grid-template-columns: 280px minmax(0, 1fr);
  gap: 18px;
}

.force-alert {
  margin-bottom: 18px;
}

.profile-summary {
  align-self: start;
  text-align: center;
}

.large-avatar {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 88px;
  height: 88px;
  margin: 8px auto 16px;
  border-radius: 28px;
  color: #fff;
  background: linear-gradient(145deg, #185844, #3c8b6e);
  box-shadow: 0 10px 26px rgba(36,117,93,.22);
  font-size: 34px;
  font-weight: 800;
}

.profile-summary h2 {
  margin: 0 0 12px;
}

.profile-summary > p {
  color: #697a73;
}

.audit-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.doctor-note {
  color: #697a73;
  font-size: 12px;
  line-height: 1.7;
  text-align: left;
}

.small {
  font-size: 12px;
  font-weight: 400;
}

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 18px;
}

.full-width {
  width: 100%;
}

@media (max-width: 760px) {
  .profile-layout,
  .form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
