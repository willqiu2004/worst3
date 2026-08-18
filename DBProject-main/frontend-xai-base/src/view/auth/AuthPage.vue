<template>
  <div class="auth-page">
    <section class="auth-intro">
      <div class="brand-mark">
        <i class="el-icon-first-aid-kit"></i>
      </div>
      <p class="eyebrow">SMART MEDICINE BOX</p>
      <h1>智能药箱<br>用药安全守护平台</h1>
      <p class="intro-copy">让老人按时用药，让家人放心看护，让社区医生连续了解服药情况。</p>
      <ul>
        <li><i class="el-icon-alarm-clock"></i> 准时提醒与服药确认</li>
        <li><i class="el-icon-user"></i> 家庭与医生协同守护</li>
        <li><i class="el-icon-data-analysis"></i> 清晰的依从性记录</li>
      </ul>
    </section>

    <section class="auth-panel">
      <div class="mobile-brand">
        <i class="el-icon-first-aid-kit"></i>
        <span>智能药箱</span>
      </div>
      <el-tabs v-model="activeTab" stretch>
        <el-tab-pane label="登录" name="login">
          <el-form ref="loginForm" :model="login" :rules="loginRules" label-position="top" @keyup.enter.native="submitLogin">
            <el-form-item label="手机号" prop="phone">
              <el-input v-model.trim="login.phone" maxlength="11" autocomplete="username" placeholder="请输入注册手机号">
                <i slot="prefix" class="el-input__icon el-icon-mobile-phone"></i>
              </el-input>
            </el-form-item>
            <el-form-item label="密码" prop="password">
              <el-input v-model="login.password" type="password" autocomplete="current-password" show-password placeholder="请输入密码">
                <i slot="prefix" class="el-input__icon el-icon-lock"></i>
              </el-input>
            </el-form-item>
            <el-button class="full-button" type="primary" :loading="submitting" @click="submitLogin">登录</el-button>
            <button class="link-button" type="button" @click="activeTab = 'forgot'">忘记密码？使用恢复码找回</button>
          </el-form>
        </el-tab-pane>

        <el-tab-pane label="注册" name="register">
          <el-form ref="registerForm" :model="register" :rules="registerRules" label-position="top">
            <div class="form-grid">
              <el-form-item label="注册身份" prop="role">
                <el-select v-model="register.role" class="full-width" placeholder="请选择身份">
                  <el-option label="老人 / 患者" value="elder"></el-option>
                  <el-option label="子女 / 监护人" value="child"></el-option>
                  <el-option label="社区医生" value="doctor"></el-option>
                </el-select>
              </el-form-item>
              <el-form-item label="姓名" prop="name">
                <el-input v-model.trim="register.name" maxlength="30" placeholder="请输入真实姓名"></el-input>
              </el-form-item>
              <el-form-item label="手机号" prop="phone">
                <el-input v-model.trim="register.phone" maxlength="11" placeholder="用于登录和关系绑定"></el-input>
              </el-form-item>
              <el-form-item label="邮箱" prop="email">
                <el-input v-model.trim="register.email" maxlength="80" placeholder="用于接收联系信息"></el-input>
              </el-form-item>
              <el-form-item label="密码" prop="password">
                <el-input v-model="register.password" type="password" show-password placeholder="至少6位"></el-input>
              </el-form-item>
              <el-form-item label="确认密码" prop="confirmPassword">
                <el-input v-model="register.confirmPassword" type="password" show-password placeholder="再次输入密码"></el-input>
              </el-form-item>
              <el-form-item label="性别">
                <el-select v-model="register.gender" class="full-width" clearable placeholder="请选择">
                  <el-option label="男" value="male"></el-option>
                  <el-option label="女" value="female"></el-option>
                  <el-option label="其他 / 不便说明" value="unknown"></el-option>
                </el-select>
              </el-form-item>
              <el-form-item label="年龄">
                <el-input-number v-model="register.age" :min="1" :max="120" controls-position="right"></el-input-number>
              </el-form-item>
            </div>
            <el-form-item label="紧急联系人" prop="emergencyContact">
              <el-input v-model.trim="register.emergencyContact" maxlength="60" placeholder="姓名及联系电话"></el-input>
            </el-form-item>

            <div v-if="register.role === 'doctor'" class="doctor-fields">
              <div class="doctor-tip"><i class="el-icon-warning-outline"></i> 医生提交执业信息后，需管理员审核通过才能绑定老人。</div>
              <div class="form-grid">
                <el-form-item label="执业证号" prop="licenseNumber">
                  <el-input v-model.trim="register.licenseNumber" maxlength="50"></el-input>
                </el-form-item>
                <el-form-item label="执业机构" prop="institution">
                  <el-input v-model.trim="register.institution" maxlength="80"></el-input>
                </el-form-item>
              </div>
              <el-form-item label="专业 / 职称">
                <el-input v-model.trim="register.specialty" maxlength="80"></el-input>
              </el-form-item>
              <el-form-item label="执业说明">
                <el-input v-model.trim="register.practiceInfo" type="textarea" :rows="3" maxlength="500" show-word-limit placeholder="可补充执业范围等信息"></el-input>
              </el-form-item>
              <el-form-item label="执业资质图片" prop="credentialFile">
                <el-upload action="" accept="image/jpeg,image/png,image/webp" :auto-upload="false" :limit="1" :on-change="handleCredentialChange" :on-remove="handleCredentialRemove">
                  <el-button size="small" type="primary" plain icon="el-icon-upload">上传执业证书 / 营业执照</el-button>
                  <div slot="tip" class="el-upload__tip">清晰完整原图，JPG/PNG/WEBP，最大 8MB。OCR 识别后仍由管理员人工复核。</div>
                </el-upload>
                <div v-if="ocrLoading" class="ocr-note"><i class="el-icon-loading"></i> 正在识别证照文字…</div>
                <el-alert v-else-if="register.ocrText" title="OCR 识别完成，请核对自动填写的信息" type="success" :closable="false" show-icon></el-alert>
              </el-form-item>
            </div>

            <el-button class="full-button" type="primary" :loading="submitting" @click="submitRegister">创建账号</el-button>
          </el-form>
        </el-tab-pane>

        <el-tab-pane label="找回密码" name="forgot">
          <div class="safe-tip">请输入注册成功时保存的恢复码。重置成功后旧恢复码立即失效，系统会生成一枚新的恢复码。</div>
          <el-form ref="forgotForm" :model="forgot" :rules="forgotRules" label-position="top">
            <el-form-item label="手机号" prop="phone">
              <el-input v-model.trim="forgot.phone" maxlength="11"></el-input>
            </el-form-item>
            <el-form-item label="恢复码" prop="recoveryCode">
              <el-input v-model.trim="forgot.recoveryCode" maxlength="100" autocomplete="off" placeholder="请输入最近一次保存的恢复码"></el-input>
            </el-form-item>
            <el-form-item label="新密码" prop="newPassword">
              <el-input v-model="forgot.newPassword" type="password" show-password></el-input>
            </el-form-item>
            <el-form-item label="确认新密码" prop="confirmPassword">
              <el-input v-model="forgot.confirmPassword" type="password" show-password></el-input>
            </el-form-item>
            <el-button class="full-button" type="primary" :loading="submitting" @click="submitForgot">重置密码</el-button>
          </el-form>
        </el-tab-pane>
      </el-tabs>
    </section>

    <el-dialog
      :title="recoveryTitle"
      :visible.sync="recoveryVisible"
      width="500px"
      append-to-body
      :show-close="false"
      :close-on-click-modal="false"
      :close-on-press-escape="false">
      <el-alert
        title="恢复码只会显示这一次"
        type="warning"
        :closable="false"
        show-icon>
      </el-alert>
      <p class="recovery-copy">{{ recoveryMessage }}</p>
      <div class="recovery-code">{{ recoveryCode }}</div>
      <div class="recovery-actions">
        <el-button size="small" icon="el-icon-document-copy" @click="copyRecoveryCode">复制恢复码</el-button>
      </div>
      <el-checkbox v-model="recoveryAcknowledged">我已将恢复码保存在安全位置</el-checkbox>
      <span slot="footer">
        <el-button type="primary" :disabled="!recoveryAcknowledged" @click="confirmRecoverySaved">我已保存，继续登录</el-button>
      </span>
    </el-dialog>
  </div>
</template>

<script>
import { get, post, upload } from '@/services/api'
import { setCurrentUser } from '@/utils/session'

var phonePattern = /^1\d{10}$/
var emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export default {
  name: 'AuthPage',
  data: function () {
    var vm = this
    return {
      activeTab: this.$route.query.mode || 'login',
      submitting: false,
      ocrLoading: false,
      login: { phone: '', password: '' },
      register: {
        role: 'elder',
        name: '',
        phone: '',
        email: '',
        password: '',
        confirmPassword: '',
        gender: '',
        age: null,
        emergencyContact: '',
        licenseNumber: '',
        institution: '',
        specialty: '',
        practiceInfo: '',
        credentialFile: null,
        ocrText: ''
      },
      forgot: { phone: '', recoveryCode: '', newPassword: '', confirmPassword: '' },
      recoveryVisible: false,
      recoveryCode: '',
      recoveryTitle: '请保存账号恢复码',
      recoveryMessage: '',
      recoveryAcknowledged: false,
      loginRules: {
        phone: [
          { required: true, message: '请输入手机号', trigger: 'blur' },
          { pattern: phonePattern, message: '请输入11位手机号', trigger: 'blur' }
        ],
        password: [{ required: true, message: '请输入密码', trigger: 'blur' }]
      },
      registerRules: {
        role: [{ required: true, message: '请选择身份', trigger: 'change' }],
        name: [{ required: true, message: '请输入姓名', trigger: 'blur' }],
        phone: [
          { required: true, message: '请输入手机号', trigger: 'blur' },
          { pattern: phonePattern, message: '请输入11位手机号', trigger: 'blur' }
        ],
        email: [
          { required: true, message: '请输入邮箱', trigger: 'blur' },
          { pattern: emailPattern, message: '邮箱格式不正确', trigger: 'blur' }
        ],
        emergencyContact: [{ required: true, message: '请输入紧急联系人', trigger: 'blur' }],
        password: [
          { required: true, message: '请输入密码', trigger: 'blur' },
          { min: 6, message: '密码至少6位', trigger: 'blur' }
        ],
        confirmPassword: [{
          validator: function (rule, value, callback) {
            if (!value) callback(new Error('请再次输入密码'))
            else if (value !== vm.register.password) callback(new Error('两次输入的密码不一致'))
            else callback()
          },
          trigger: 'blur'
        }],
        licenseNumber: [{
          validator: function (rule, value, callback) {
            if (this.register.role === 'doctor' && !value) callback(new Error('请输入执业证号'))
            else callback()
          }.bind(this),
          trigger: 'blur'
        }],
        institution: [{
          validator: function (rule, value, callback) {
            if (this.register.role === 'doctor' && !value) callback(new Error('请输入执业机构'))
            else callback()
          }.bind(this),
          trigger: 'blur'
        }],
        credentialFile: [{ validator: function (rule, value, callback) {
          if (this.register.role === 'doctor' && !this.register.credentialFile) callback(new Error('请上传执业资质图片'))
          else callback()
        }.bind(this), trigger: 'change' }]
      },
      forgotRules: {
        phone: [
          { required: true, message: '请输入手机号', trigger: 'blur' },
          { pattern: phonePattern, message: '请输入11位手机号', trigger: 'blur' }
        ],
        recoveryCode: [{ required: true, message: '请输入恢复码', trigger: 'blur' }],
        newPassword: [
          { required: true, message: '请输入新密码', trigger: 'blur' },
          { min: 6, message: '密码至少6位', trigger: 'blur' }
        ],
        confirmPassword: [{
          validator: function (rule, value, callback) {
            if (!value) callback(new Error('请再次输入密码'))
            else if (value !== vm.forgot.newPassword) callback(new Error('两次输入的密码不一致'))
            else callback()
          },
          trigger: 'blur'
        }]
      }
    }
  },
  methods: {
    handleCredentialChange: function (file) {
      var raw = file.raw
      if (!raw) return
      if (raw.size > 8 * 1024 * 1024) { this.$message.error('资质图片不能超过 8MB'); return }
      this.register.credentialFile = raw
      this.register.ocrText = ''
      var form = new FormData()
      form.append('file', raw)
      this.ocrLoading = true
      upload('/auth/doctor-credential/ocr', form).then(function (data) {
        this.register.ocrText = data.ocrText || ''
        if (data.licenseNo) this.register.licenseNumber = data.licenseNo
        if (data.institution) this.register.institution = data.institution
        this.$refs.registerForm.validateField('credentialFile')
      }.bind(this)).catch(function (error) {
        this.register.credentialFile = null
        this.$message.error(error.message)
      }.bind(this)).finally(function () { this.ocrLoading = false }.bind(this))
    },
    handleCredentialRemove: function () { this.register.credentialFile = null; this.register.ocrText = '' },
    finishLogin: function (data) {
      var source = data && data.user ? data.user : data
      if (source) setCurrentUser(source)
      return get('/auth/profile').then(function (profile) {
        var user = setCurrentUser(Object.assign({}, source || {}, profile || {}))
        var target = user && user.mustChangePassword
          ? { path: '/profile', query: { forcePassword: '1' } }
          : (this.$route.query.redirect || '/home')
        this.$router.replace(target)
      }.bind(this)).catch(function (error) {
        if (source && (source.role || source.roleCode)) {
          var user = setCurrentUser(source)
          var target = user && user.mustChangePassword
            ? { path: '/profile', query: { forcePassword: '1' } }
            : (this.$route.query.redirect || '/home')
          this.$router.replace(target)
          return
        }
        throw error
      }.bind(this))
    },
    submitLogin: function () {
      this.$refs.loginForm.validate(function (valid) {
        if (!valid) return
        this.submitting = true
        post('/auth/login', this.login)
          .then(this.finishLogin)
          .catch(function (error) { this.$message.error(error.message) }.bind(this))
          .finally(function () { this.submitting = false }.bind(this))
      }.bind(this))
    },
    submitRegister: function () {
      this.$refs.registerForm.validate(function (valid) {
        if (!valid) return
        var payload = Object.assign({}, this.register)
        var credentialFile = payload.credentialFile
        delete payload.credentialFile
        delete payload.ocrText
        delete payload.confirmPassword
        if (payload.role === 'doctor') {
          payload.doctorProfile = {
            licenseNo: payload.licenseNumber,
            institution: payload.institution,
            specialty: payload.specialty,
            practiceInfo: payload.practiceInfo
          }
        }
        delete payload.licenseNumber
        delete payload.institution
        delete payload.specialty
        delete payload.practiceInfo
        this.submitting = true
        var request = post('/auth/register', payload)
        if (payload.role === 'doctor') {
          var form = new FormData()
          form.append('payload', JSON.stringify(payload))
          form.append('credential', credentialFile)
          request = upload('/auth/register', form)
        }
        request
          .then(function (data) {
            this.login.phone = payload.phone
            this.showRecoveryCode(
              data && data.recoveryCode,
              '注册成功，请保存恢复码',
              payload.role === 'doctor'
                ? '医生账号已创建并进入审核。请先保存恢复码，它是忘记密码时的唯一自助核验凭据。'
                : '账号已创建。请先保存恢复码，它是忘记密码时的唯一自助核验凭据。'
            )
          }.bind(this))
          .catch(function (error) { this.$message.error(error.message) }.bind(this))
          .finally(function () { this.submitting = false }.bind(this))
      }.bind(this))
    },
    submitForgot: function () {
      this.$refs.forgotForm.validate(function (valid) {
        if (!valid) return
        this.submitting = true
        post('/auth/forgot-password', {
          phone: this.forgot.phone,
          recoveryCode: this.forgot.recoveryCode,
          newPassword: this.forgot.newPassword
        })
          .then(function (data) {
            this.login.phone = this.forgot.phone
            this.showRecoveryCode(
              data && data.recoveryCode,
              '密码已重置，请保存新恢复码',
              '旧恢复码已经失效。请保存下面的新恢复码，之后只能使用这枚恢复码再次找回密码。'
            )
          }.bind(this))
          .catch(function (error) { this.$message.error(error.message) }.bind(this))
          .finally(function () { this.submitting = false }.bind(this))
      }.bind(this))
    },
    showRecoveryCode: function (code, title, message) {
      if (!code) {
        this.$message.error('操作成功，但服务端未返回恢复码，请联系管理员处理')
        return
      }
      this.recoveryCode = code
      this.recoveryTitle = title
      this.recoveryMessage = message
      this.recoveryAcknowledged = false
      this.recoveryVisible = true
    },
    copyRecoveryCode: function () {
      if (!navigator.clipboard || !navigator.clipboard.writeText) {
        this.$message.info('请选中恢复码并手动复制')
        return
      }
      navigator.clipboard.writeText(this.recoveryCode).then(function () {
        this.$message.success('恢复码已复制')
      }.bind(this)).catch(function () {
        this.$message.info('复制失败，请选中恢复码手动复制')
      }.bind(this))
    },
    confirmRecoverySaved: function () {
      if (!this.recoveryAcknowledged) return
      this.recoveryVisible = false
      this.activeTab = 'login'
    }
  }
}
</script>

<style scoped>
.auth-page {
  display: grid;
  grid-template-columns: minmax(360px, .85fr) minmax(520px, 1.15fr);
  min-height: 100vh;
  background: #f4f8f6;
}

.auth-intro {
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 64px 10%;
  color: #fff;
  background:
    radial-gradient(circle at 20% 20%, rgba(255,255,255,.16), transparent 33%),
    linear-gradient(145deg, #185844, #24755d 58%, #397f69);
}

.brand-mark,
.mobile-brand i {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 58px;
  height: 58px;
  border-radius: 16px;
  background: rgba(255,255,255,.15);
  font-size: 31px;
}

.eyebrow {
  margin: 28px 0 8px;
  color: rgba(255,255,255,.72);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 2px;
}

.auth-intro h1 {
  margin: 0;
  font-size: clamp(35px, 4vw, 54px);
  line-height: 1.25;
}

.intro-copy {
  max-width: 520px;
  margin: 24px 0;
  color: rgba(255,255,255,.86);
  font-size: 17px;
  line-height: 1.9;
}

.auth-intro ul {
  margin: 12px 0 0;
  padding: 0;
  list-style: none;
}

.auth-intro li {
  margin: 15px 0;
  font-size: 15px;
}

.auth-intro li i {
  width: 26px;
}

.auth-panel {
  width: min(660px, calc(100% - 48px));
  margin: auto;
  padding: 32px 38px;
  border: 1px solid #dce8e2;
  border-radius: 18px;
  background: #fff;
  box-shadow: 0 18px 48px rgba(31, 91, 70, .12);
}

.mobile-brand {
  display: none;
  align-items: center;
  gap: 12px;
  margin-bottom: 20px;
  color: #185844;
  font-size: 21px;
  font-weight: 800;
}

.mobile-brand i {
  width: 42px;
  height: 42px;
  font-size: 23px;
  color: #fff;
  background: #24755d;
}

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 16px;
}

.full-width,
.full-button {
  width: 100%;
}

.full-button {
  min-height: 42px;
  margin-top: 4px;
  font-size: 16px;
}

.link-button {
  width: 100%;
  margin-top: 16px;
  border: 0;
  color: #24755d;
  background: transparent;
  cursor: pointer;
}

.doctor-fields {
  margin: 2px 0 16px;
  padding: 14px 16px 0;
  border-radius: 10px;
  background: #f4f8f6;
}
.ocr-note { margin: 10px 0; color: #24755d; }

.doctor-tip,
.safe-tip {
  margin-bottom: 15px;
  color: #6c5c2f;
  font-size: 13px;
  line-height: 1.7;
}

.safe-tip {
  padding: 12px 14px;
  border-radius: 8px;
  background: #fff7e6;
}

.recovery-copy {
  margin: 18px 0 12px;
  color: #5d6f68;
  line-height: 1.7;
}

.recovery-code {
  padding: 16px;
  overflow-wrap: anywhere;
  border: 1px dashed #d69b33;
  border-radius: 8px;
  color: #6b4511;
  background: #fffaf0;
  font-family: Consolas, Monaco, monospace;
  font-size: 20px;
  font-weight: 700;
  letter-spacing: 1px;
  text-align: center;
  user-select: all;
}

.recovery-actions {
  margin: 10px 0 16px;
  text-align: right;
}

@media (max-width: 900px) {
  .auth-page {
    display: block;
    padding: 28px 0;
  }
  .auth-intro {
    display: none;
  }
  .auth-panel {
    width: min(640px, calc(100% - 28px));
    padding: 26px;
  }
  .mobile-brand {
    display: flex;
  }
}

@media (max-width: 520px) {
  .form-grid {
    grid-template-columns: 1fr;
  }
  .auth-panel {
    padding: 20px 18px;
  }
}
</style>
