<template>
  <el-container class="app-shell">
    <el-aside class="sidebar" :class="{ open: mobileOpen }" width="238px">
      <div class="brand" @click="$router.push('/home')">
        <span class="brand-icon"><i class="el-icon-first-aid-kit"></i></span>
        <span>
          <strong>智能药箱</strong>
          <small>用药安全守护</small>
        </span>
      </div>
      <el-menu
        class="nav-menu"
        :default-active="$route.path"
        router
        background-color="transparent"
        text-color="#d8ebe3"
        active-text-color="#ffffff"
        @select="mobileOpen = false">
        <el-menu-item v-for="item in menu" :key="item.path" :index="item.path">
          <i :class="item.icon"></i>
          <span slot="title">{{ item.label }}</span>
        </el-menu-item>
      </el-menu>
      <div class="sidebar-footer">
        <div class="user-avatar">{{ avatarText }}</div>
        <div class="user-summary">
          <strong>{{ user.name || user.phone }}</strong>
          <small>{{ roleName }}</small>
        </div>
      </div>
    </el-aside>

    <div v-if="mobileOpen" class="mobile-mask" @click="mobileOpen = false"></div>

    <el-container class="content-shell">
      <el-header class="topbar" height="68px">
        <button class="menu-toggle" type="button" aria-label="打开导航" @click="mobileOpen = true">
          <i class="el-icon-menu"></i>
        </button>
        <div>
          <strong>{{ currentTitle }}</strong>
          <span class="today">{{ today }}</span>
        </div>
        <div class="top-actions">
          <el-button
            v-if="user.role === 'elder'"
            class="font-size-button"
            :type="largeFont ? 'primary' : 'default'"
            icon="el-icon-zoom-in"
            @click="toggleLargeFont">
            {{ largeFont ? '标准字体' : '放大字体' }}
          </el-button>
          <el-select
            v-model="timezone"
            class="timezone-select"
            size="small"
            aria-label="显示时区"
            @change="changeTimezone">
            <el-option
              v-for="item in timezoneOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value">
              <span>{{ item.label }}</span>
              <small class="timezone-option-detail">{{ item.detail }}</small>
            </el-option>
          </el-select>
          <el-badge v-if="user.role !== 'admin'" :value="unread || ''" :hidden="!unread">
            <el-button icon="el-icon-bell" circle aria-label="通知" @click="$router.push('/notifications')"></el-button>
          </el-badge>
          <el-dropdown trigger="click" @command="handleCommand">
            <span class="profile-trigger">
              {{ user.name || user.phone }}
              <i class="el-icon-arrow-down el-icon--right"></i>
            </span>
            <el-dropdown-menu slot="dropdown">
              <el-dropdown-item command="profile">个人资料</el-dropdown-item>
              <el-dropdown-item command="logout" divided>退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </el-dropdown>
        </div>
      </el-header>
      <el-main class="main-content">
        <router-view :key="$route.fullPath + ':' + timezone"/>
      </el-main>
    </el-container>
    <!-- 所有已登录角色共用的 RAG 问答入口。 -->
    <rag-floating-button />
  </el-container>
</template>

<script>
import RagFloatingButton from '@/components/RagFloatingButton'
import { get, post } from '@/services/api'
import { clearCurrentUser, getCurrentUser, roleLabel, setCurrentUser } from '@/utils/session'
import { listFrom, todayText } from '@/utils/data'
import {
  TIMEZONE_OPTIONS,
  formatBackendTime,
  formatCurrentDate,
  getTimezone,
  parseBackendDateTime,
  setTimezone
} from '@/utils/timezone'

var MENUS = {
  elder: [
    { path: '/dashboard', label: '今日用药', icon: 'el-icon-alarm-clock' },
    { path: '/plans', label: '用药计划', icon: 'el-icon-document-checked' },
    { path: '/records', label: '服药记录', icon: 'el-icon-data-analysis' },
    { path: '/relations', label: '家人与医生', icon: 'el-icon-connection' },
    { path: '/notifications', label: '通知与指导', icon: 'el-icon-bell' },
    { path: '/profile', label: '个人资料', icon: 'el-icon-user' }
  ],
  child: [
    { path: '/home', label: '看护首页', icon: 'el-icon-s-home' },
    { path: '/dashboard', label: '老人今日状态', icon: 'el-icon-alarm-clock' },
    { path: '/plans', label: '代录用药计划', icon: 'el-icon-document-add' },
    { path: '/records', label: '老人服药记录', icon: 'el-icon-data-analysis' },
    { path: '/relations', label: '家庭绑定与关怀', icon: 'el-icon-connection' },
    { path: '/notifications', label: '漏服通知', icon: 'el-icon-bell' },
    { path: '/profile', label: '个人资料', icon: 'el-icon-user' }
  ],
  doctor: [
    { path: '/home', label: '医生首页', icon: 'el-icon-s-home' },
    { path: '/doctor-patients', label: '我的老人', icon: 'el-icon-user-solid', requiresApproval: true },
    { path: '/records', label: '患者服药记录', icon: 'el-icon-data-analysis', requiresApproval: true },
    { path: '/relations', label: '患者绑定', icon: 'el-icon-connection', requiresApproval: true },
    { path: '/notifications', label: '通知', icon: 'el-icon-bell' },
    { path: '/profile', label: '个人资料', icon: 'el-icon-user' }
  ],
  admin: [
    { path: '/home', label: '管理首页', icon: 'el-icon-s-home' },
    { path: '/admin/users', label: '用户与医生审核', icon: 'el-icon-s-check' },
    { path: '/admin/medicines', label: '药品基础信息', icon: 'el-icon-first-aid-kit' },
    { path: '/admin/rag', label: 'RAG 知识库管理', icon: 'el-icon-collection' },
    { path: '/admin/logs', label: '操作日志', icon: 'el-icon-tickets' },
    { path: '/profile', label: '个人资料', icon: 'el-icon-user' }
  ]
}

export default {
  name: 'AppShell',
  components: { RagFloatingButton: RagFloatingButton },
  data: function () {
    return {
      user: getCurrentUser() || {},
      unread: 0,
      mobileOpen: false,
      timezone: getTimezone(),
      timezoneOptions: TIMEZONE_OPTIONS,
      reminderTimer: null,
      notificationTimer: null,
      largeFont: false
    }
  },
  computed: {
    menu: function () {
      var items = MENUS[this.user.role] || MENUS.elder
      if (this.user.role !== 'doctor') return items
      var doctor = this.user.doctorProfile || this.user.doctor_profile || {}
      var status = doctor.auditStatus || doctor.audit_status || this.user.doctorAuditStatus || this.user.auditStatus
      var approved = ['approved', '已通过', 1, true].indexOf(status) !== -1
      return items.filter(function (item) { return approved || !item.requiresApproval })
    },
    roleName: function () {
      return roleLabel(this.user.role)
    },
    avatarText: function () {
      return String(this.user.name || this.user.phone || '用').slice(-1)
    },
    currentTitle: function () {
      var current = this.menu.find(function (item) { return item.path === this.$route.path }.bind(this))
      return current ? current.label : '智能药箱'
    },
    today: function () {
      return formatCurrentDate(this.timezone)
    }
  },
  created: function () {
    this.largeFont = this.user.role === 'elder' && window.localStorage.getItem('smart_medbox_large_font') === 'on'
    this.applyLargeFont()
    window.addEventListener('medbox-session-expired', this.sessionExpired)
    window.addEventListener('medbox-reminder-refresh', this.pollMedicationReminders)
    window.addEventListener('medbox-notifications-changed', this.loadUnread)
    window.addEventListener('medbox-timezone-changed', this.syncTimezone)
    window.addEventListener('storage', this.syncTimezone)
    this.refreshProfile()
    this.loadUnread()
    if (this.user.role !== 'admin') {
      this.notificationTimer = window.setInterval(this.loadUnread, 60000)
    }
    if (this.user.role === 'elder') {
      this.pollMedicationReminders()
      this.reminderTimer = window.setInterval(this.pollMedicationReminders, 60000)
    }
  },
  beforeDestroy: function () {
    window.removeEventListener('medbox-session-expired', this.sessionExpired)
    window.removeEventListener('medbox-reminder-refresh', this.pollMedicationReminders)
    window.removeEventListener('medbox-notifications-changed', this.loadUnread)
    window.removeEventListener('medbox-timezone-changed', this.syncTimezone)
    window.removeEventListener('storage', this.syncTimezone)
    if (this.reminderTimer) window.clearInterval(this.reminderTimer)
    if (this.notificationTimer) window.clearInterval(this.notificationTimer)
    if (window.speechSynthesis) window.speechSynthesis.cancel()
    document.documentElement.classList.remove('elder-large-font')
  },
  methods: {
    toggleLargeFont: function () {
      this.largeFont = !this.largeFont
      window.localStorage.setItem('smart_medbox_large_font', this.largeFont ? 'on' : 'off')
      this.applyLargeFont()
      this.$message.success(this.largeFont ? '已开启放大字体' : '已恢复标准字体')
    },
    applyLargeFont: function () {
      document.documentElement.classList.toggle('elder-large-font', this.user.role === 'elder' && this.largeFont)
    },
    changeTimezone: function (timezone) {
      this.timezone = setTimezone(timezone)
      this.$message.success('显示时区已切换为' + this.timezoneOptions.find(function (item) {
        return item.value === timezone
      }).label)
      this.pollMedicationReminders()
    },
    syncTimezone: function () {
      this.timezone = getTimezone()
    },
    refreshProfile: function () {
      get('/auth/profile').then(function (profile) {
        this.user = setCurrentUser(profile) || this.user
      }.bind(this)).catch(function () {})
    },
    loadUnread: function () {
      if (this.user.role === 'admin') return
      get('/notifications', { unread: 1 }).then(function (data) {
        if (data && typeof data.unreadCount === 'number') this.unread = data.unreadCount
        else this.unread = listFrom(data, ['notifications', 'items']).length
      }.bind(this)).catch(function () {})
    },
    pollMedicationReminders: function () {
      if (this.user.role !== 'elder') return
      var date = todayText()
      get('/tasks', { date: date }).then(function (data) {
        var now = new Date()
        var groups = {}
        listFrom(data, ['tasks', 'items']).forEach(function (task) {
          if (String(task.status || 'pending').toLowerCase() !== 'pending') return
          var scheduled = String(task.scheduledAt || task.scheduled_at || task.time || '')
          var timeText = formatBackendTime(scheduled, this.timezone)
          var due = parseBackendDateTime(scheduled)
          if (!due) return
          var minutes = (now.getTime() - due.getTime()) / 60000
          if (minutes < 0 || minutes > 60) return
          var medicineName = task.medicineName || task.medicine_name || '未命名药品'
          var identity = task.id || task.taskId || [
            medicineName,
            task.specification || '',
            timeText
          ].join('|')
          var storageKey = 'medbox_prompt_' + date + '_' + identity
          if (window.sessionStorage.getItem(storageKey)) return
          if (!groups[timeText]) groups[timeText] = []
          groups[timeText].push({
            task: task,
            medicineName: medicineName,
            storageKey: storageKey
          })
        })
        Object.keys(groups).sort().forEach(function (timeText) {
          var entries = groups[timeText]
          entries.forEach(function (entry) {
            window.sessionStorage.setItem(entry.storageKey, '1')
          })
          var medicineText = entries.map(function (entry) {
            var task = entry.task
            var specification = task.specification ? '（' + task.specification + '）' : ''
            return entry.medicineName + specification + '，每次' + (task.dose || '按计划用量')
          }).join('；')
          var message = timeText + ' 该服药了：' + medicineText
          this.$notify({
            title: '到服药时间了',
            message: message,
            type: 'warning',
            duration: 0,
            position: 'top-right'
          })
          if (
            window.localStorage.getItem('smart_medbox_voice') !== 'off' &&
            window.speechSynthesis &&
            window.SpeechSynthesisUtterance
          ) {
            var utterance = new window.SpeechSynthesisUtterance(message)
            utterance.lang = 'zh-CN'
            utterance.rate = 0.88
            window.speechSynthesis.speak(utterance)
          }
        }.bind(this))
      }.bind(this)).catch(function () {})
    },
    handleCommand: function (command) {
      if (command === 'profile') this.$router.push('/profile')
      if (command === 'logout') this.logout()
    },
    logout: function () {
      post('/auth/logout').catch(function () {}).finally(function () {
        clearCurrentUser()
        var navigation = this.$router.replace('/login')
        if (navigation && typeof navigation.catch === 'function') navigation.catch(function () {})
      }.bind(this))
    },
    sessionExpired: function () {
      clearCurrentUser()
      if (this.$route.path !== '/login') {
        this.$message.warning('登录已过期，请重新登录')
        var navigation = this.$router.replace('/login')
        if (navigation && typeof navigation.catch === 'function') navigation.catch(function () {})
      }
    }
  }
}
</script>

<style scoped>
.app-shell {
  min-height: 100vh;
}

.sidebar {
  position: fixed;
  z-index: 30;
  top: 0;
  bottom: 0;
  left: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  color: #fff;
  background:
    radial-gradient(circle at 20% 0, rgba(255,255,255,.1), transparent 28%),
    linear-gradient(180deg, #185844, #1f6a51);
  box-shadow: 8px 0 24px rgba(24, 88, 68, .12);
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 82px;
  padding: 16px 20px;
  border-bottom: 1px solid rgba(255,255,255,.11);
  cursor: pointer;
}

.brand-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 42px;
  height: 42px;
  border-radius: 12px;
  background: rgba(255,255,255,.14);
  font-size: 23px;
}

.brand strong,
.brand small {
  display: block;
}

.brand strong {
  font-size: 18px;
}

.brand small {
  margin-top: 4px;
  color: rgba(255,255,255,.68);
  font-size: 11px;
  letter-spacing: 1px;
}

.nav-menu {
  flex: 1;
  padding: 12px 10px;
  border-right: 0;
}

.nav-menu .el-menu-item {
  height: 50px;
  margin: 4px 0;
  border-radius: 9px;
  line-height: 50px;
}

.nav-menu .el-menu-item i {
  color: inherit;
}

.nav-menu .el-menu-item.is-active {
  background: rgba(255,255,255,.15) !important;
  font-weight: 700;
}

.sidebar-footer {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 12px;
  padding: 12px;
  border-radius: 10px;
  background: rgba(0,0,0,.1);
}

.user-avatar {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  color: #185844;
  background: #fff;
  font-weight: 800;
}

.user-summary {
  min-width: 0;
}

.user-summary strong,
.user-summary small {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.user-summary small {
  margin-top: 3px;
  color: rgba(255,255,255,.67);
  font-size: 11px;
}

.content-shell {
  min-width: 0;
  margin-left: 238px;
}

.topbar {
  position: sticky;
  z-index: 20;
  top: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid #dce8e2;
  background: rgba(255,255,255,.93);
  backdrop-filter: blur(10px);
}

.topbar strong {
  color: #20312b;
  font-size: 18px;
}

.today {
  margin-left: 12px;
  color: #697a73;
  font-size: 13px;
}

.top-actions {
  display: flex;
  align-items: center;
  gap: 18px;
}

.timezone-select {
  width: 92px;
}
.font-size-button { font-weight: 700; }

.timezone-option-detail {
  float: right;
  margin-left: 18px;
  color: #84958f;
}

.profile-trigger {
  color: #355249;
  cursor: pointer;
}

.main-content {
  min-height: calc(100vh - 68px);
  padding: 24px;
  background: #f4f8f6;
}

.menu-toggle,
.mobile-mask {
  display: none;
}

@media (max-width: 820px) {
  .sidebar {
    transform: translateX(-100%);
    transition: transform .2s ease;
  }
  .sidebar.open {
    transform: translateX(0);
  }
  .content-shell {
    margin-left: 0;
  }
  .mobile-mask {
    position: fixed;
    z-index: 25;
    inset: 0;
    display: block;
    background: rgba(17, 33, 27, .42);
  }
  .menu-toggle {
    display: inline-flex;
    margin-right: 12px;
    border: 0;
    color: #185844;
    background: transparent;
    font-size: 23px;
  }
  .topbar {
    justify-content: flex-start;
  }
  .top-actions {
    margin-left: auto;
  }
  .today {
    display: none;
  }
}

@media (max-width: 520px) {
  .main-content {
    padding: 16px 12px;
  }
  .profile-trigger {
    font-size: 0;
  }
  .profile-trigger i {
    font-size: 15px;
  }
  .timezone-select {
    width: 78px;
  }
  .font-size-button { padding: 9px 10px; }
  .font-size-button span { display: none; }
}
</style>
