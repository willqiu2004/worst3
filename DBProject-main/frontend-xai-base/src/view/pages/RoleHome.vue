<template>
  <div class="page">
    <section class="welcome">
      <div>
        <p class="eyebrow">{{ roleName }}</p>
        <h1>{{ greeting }}，{{ user.name || user.phone }}</h1>
        <p>{{ welcomeText }}</p>
      </div>
      <div class="shield"><i :class="roleIcon"></i></div>
    </section>

    <div class="page-heading">
      <div>
        <h1>常用功能</h1>
        <p>首版只保留与当前身份相关的核心用药流程。</p>
      </div>
    </div>

    <section class="feature-grid">
      <button
        v-for="item in features"
        :key="item.path"
        class="feature-card"
        :class="{ disabled: item.disabled }"
        :disabled="item.disabled"
        type="button"
        @click="openFeature(item)">
        <span class="feature-icon" :class="item.tone"><i :class="item.icon"></i></span>
        <span class="feature-copy">
          <strong>{{ item.title }}</strong>
          <small>{{ item.description }}</small>
        </span>
        <i class="el-icon-arrow-right arrow"></i>
      </button>
    </section>

    <el-alert
      v-if="user.role === 'doctor' && !isApprovedDoctor"
      :title="doctorAlertTitle"
      :description="doctorAlertDescription"
      type="warning"
      show-icon
      :closable="false">
    </el-alert>
  </div>
</template>

<script>
import { getCurrentUser, roleLabel } from '@/utils/session'
import { getTimezone, hourInTimezone } from '@/utils/timezone'

var FEATURES = {
  elder: [
    { path: '/dashboard', title: '今日用药', description: '查看提醒并确认服药', icon: 'el-icon-alarm-clock', tone: 'green' },
    { path: '/plans', title: '用药计划', description: '维护药品与服药时间', icon: 'el-icon-document-checked', tone: 'blue' },
    { path: '/records', title: '服药记录', description: '日历与周月依从率', icon: 'el-icon-data-analysis', tone: 'orange' },
    { path: '/relations', title: '协同守护', description: '绑定家人和社区医生', icon: 'el-icon-connection', tone: 'purple' },
    { path: '/notifications', title: '通知与指导', description: '查看提醒和医生指导', icon: 'el-icon-bell', tone: 'red' },
    { path: '/profile', title: '个人资料', description: '维护联系方式', icon: 'el-icon-user', tone: 'gray' }
  ],
  child: [
    { path: '/relations', title: '绑定老人', description: '发起绑定并等待老人同意', icon: 'el-icon-connection', tone: 'green' },
    { path: '/dashboard', title: '今日状态', description: '查看老人今日任务与完成率', icon: 'el-icon-alarm-clock', tone: 'purple' },
    { path: '/plans', title: '代录计划', description: '为已绑定老人录入计划', icon: 'el-icon-document-add', tone: 'blue' },
    { path: '/records', title: '服药状态', description: '查看今日、周月和历史', icon: 'el-icon-data-analysis', tone: 'orange' },
    { path: '/notifications', title: '漏服通知', description: '及时处理老人漏服提醒', icon: 'el-icon-bell', tone: 'red' },
    { path: '/profile', title: '个人资料', description: '维护联系方式', icon: 'el-icon-user', tone: 'gray' }
  ],
  doctor: [
    { path: '/doctor-patients', title: '患者概览', description: '只读查看计划和依从率', icon: 'el-icon-user-solid', tone: 'green', requiresApproval: true },
    { path: '/records', title: '服药记录', description: '查看患者日历与漏服分析', icon: 'el-icon-data-analysis', tone: 'purple', requiresApproval: true },
    { path: '/relations', title: '患者绑定', description: '建立双向确认关系', icon: 'el-icon-connection', tone: 'blue', requiresApproval: true },
    { path: '/notifications', title: '消息通知', description: '查看关系与系统消息', icon: 'el-icon-bell', tone: 'orange' },
    { path: '/profile', title: '执业资料', description: '查看个人与认证信息', icon: 'el-icon-user', tone: 'gray' }
  ],
  admin: [
    { path: '/admin/users', title: '账号与审核', description: '账号状态和医生认证', icon: 'el-icon-s-check', tone: 'green' },
    { path: '/admin/medicines', title: '药品基础信息', description: '维护药品、条码和分类值', icon: 'el-icon-first-aid-kit', tone: 'blue' },
    { path: '/admin/logs', title: '操作日志', description: '查看关键后台操作', icon: 'el-icon-tickets', tone: 'orange' },
    { path: '/profile', title: '个人资料', description: '维护管理员资料', icon: 'el-icon-user', tone: 'gray' }
  ]
}

export default {
  name: 'RoleHome',
  data: function () {
    return { user: getCurrentUser() || {} }
  },
  computed: {
    roleName: function () { return roleLabel(this.user.role) },
    features: function () {
      return (FEATURES[this.user.role] || []).map(function (item) {
        return Object.assign({}, item, {
          disabled: Boolean(item.requiresApproval && !this.isApprovedDoctor)
        })
      }.bind(this))
    },
    greeting: function () {
      var hour = hourInTimezone(getTimezone())
      if (hour < 11) return '早上好'
      if (hour < 14) return '中午好'
      if (hour < 18) return '下午好'
      return '晚上好'
    },
    welcomeText: function () {
      return {
        elder: '今天也请按时服药，确认后家人就能安心。',
        child: '随时了解家中老人的服药状态，漏服会及时通知。',
        doctor: '连续查看已绑定老人的服药数据，并给予简明指导。',
        admin: '维护基础资料、医生审核和关键操作记录。'
      }[this.user.role] || '欢迎使用智能药箱。'
    },
    roleIcon: function () {
      return {
        elder: 'el-icon-alarm-clock',
        child: 'el-icon-connection',
        doctor: 'el-icon-first-aid-kit',
        admin: 'el-icon-setting'
      }[this.user.role] || 'el-icon-user'
    },
    doctorAuditStatus: function () {
      var doctor = this.user.doctorProfile || this.user.doctor_profile || {}
      return doctor.auditStatus || doctor.audit_status || this.user.doctorAuditStatus || this.user.auditStatus || 'pending'
    },
    isApprovedDoctor: function () {
      return ['approved', '已通过', 1, true].indexOf(this.doctorAuditStatus) !== -1
    },
    doctorAlertTitle: function () {
      return this.doctorAuditStatus === 'rejected' ? '医生认证未通过' : '医生账号仍在审核中'
    },
    doctorAlertDescription: function () {
      return this.doctorAuditStatus === 'rejected'
        ? '请在个人资料中核对并重新提交执业信息，审核通过后才能绑定或查看患者。'
        : '审核通过后才能与老人建立绑定关系并查看患者数据。'
    }
  },
  methods: {
    openFeature: function (item) {
      if (item.disabled) {
        this.$message.warning('医生认证通过后才能使用该功能')
        return
      }
      this.$router.push(item.path)
    }
  }
}
</script>

<style scoped>
.welcome {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 210px;
  margin-bottom: 28px;
  padding: 34px 42px;
  overflow: hidden;
  border-radius: 18px;
  color: #fff;
  background:
    radial-gradient(circle at 82% 18%, rgba(255,255,255,.16), transparent 25%),
    linear-gradient(135deg, #185844, #2c7b61);
  box-shadow: 0 16px 36px rgba(31, 91, 70, .16);
}

.welcome .eyebrow {
  margin: 0 0 10px;
  color: rgba(255,255,255,.72);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 1.4px;
}

.welcome h1 {
  margin: 0 0 12px;
  font-size: 30px;
}

.welcome p:last-child {
  margin: 0;
  color: rgba(255,255,255,.84);
  line-height: 1.8;
}

.shield {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 108px;
  height: 108px;
  border: 1px solid rgba(255,255,255,.24);
  border-radius: 28px;
  background: rgba(255,255,255,.12);
  font-size: 52px;
  transform: rotate(4deg);
}

.feature-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 22px;
}

.feature-card {
  display: flex;
  align-items: center;
  min-height: 112px;
  padding: 18px;
  border: 1px solid #dce8e2;
  border-radius: 14px;
  color: #20312b;
  background: #fff;
  box-shadow: 0 8px 22px rgba(31,91,70,.07);
  text-align: left;
  cursor: pointer;
  transition: transform .15s ease, box-shadow .15s ease;
}

.feature-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 12px 26px rgba(31,91,70,.12);
}

.feature-card.disabled {
  opacity: .52;
  box-shadow: none;
  cursor: not-allowed;
}

.feature-card.disabled:hover {
  transform: none;
}

.feature-icon {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 52px;
  height: 52px;
  border-radius: 14px;
  font-size: 25px;
}

.feature-icon.green { color: #24755d; background: #eaf5f0; }
.feature-icon.blue { color: #2f6f9f; background: #eaf2f8; }
.feature-icon.orange { color: #b7680b; background: #fff3df; }
.feature-icon.purple { color: #76549a; background: #f1ebf7; }
.feature-icon.red { color: #b6423c; background: #fbeceb; }
.feature-icon.gray { color: #526761; background: #eef2f0; }

.feature-copy {
  min-width: 0;
  margin-left: 14px;
}

.feature-copy strong,
.feature-copy small {
  display: block;
}

.feature-copy strong {
  margin-bottom: 7px;
  font-size: 16px;
}

.feature-copy small {
  color: #697a73;
  line-height: 1.5;
}

.arrow {
  margin-left: auto;
  color: #a4b3ad;
}

@media (max-width: 1000px) {
  .feature-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 560px) {
  .welcome {
    min-height: 180px;
    padding: 26px 22px;
  }
  .welcome h1 {
    font-size: 24px;
  }
  .shield {
    display: none;
  }
  .feature-grid {
    grid-template-columns: 1fr;
  }
}
</style>
