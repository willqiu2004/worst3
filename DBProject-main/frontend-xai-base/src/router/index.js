import Vue from 'vue'
import Router from 'vue-router'

import AuthPage from '@/view/auth/AuthPage'
import AppShell from '@/view/layout/AppShell'
import RoleHome from '@/view/pages/RoleHome'
import Dashboard from '@/view/pages/Dashboard'
import Plans from '@/view/pages/Plans'
import Records from '@/view/pages/Records'
import Relations from '@/view/pages/Relations'
import DoctorPatients from '@/view/pages/DoctorPatients'
import Notifications from '@/view/pages/Notifications'
import Profile from '@/view/pages/Profile'
import AdminUsers from '@/view/pages/AdminUsers'
import AdminMedicines from '@/view/pages/AdminMedicines'
import AdminLogs from '@/view/pages/AdminLogs'
import AdminRag from '@/view/pages/AdminRag'
import RagChat from '@/view/pages/RagChat'
import { getCurrentUser } from '@/utils/session'

Vue.use(Router)

var router = new Router({
  mode: 'hash',
  routes: [
    {
      path: '/login',
      name: 'login',
      component: AuthPage,
      meta: { public: true }
    },
    {
      path: '/',
      component: AppShell,
      children: [
        { path: '', redirect: '/home' },
        { path: 'home', name: 'home', component: RoleHome },
        { path: 'dashboard', name: 'dashboard', component: Dashboard, meta: { roles: ['elder', 'child'] } },
        { path: 'plans', name: 'plans', component: Plans, meta: { roles: ['elder', 'child'] } },
        { path: 'records', name: 'records', component: Records, meta: { roles: ['elder', 'child', 'doctor'] } },
        { path: 'relations', name: 'relations', component: Relations, meta: { roles: ['elder', 'child', 'doctor'] } },
        { path: 'doctor-patients', name: 'doctor-patients', component: DoctorPatients, meta: { roles: ['doctor'] } },
        { path: 'notifications', name: 'notifications', component: Notifications, meta: { roles: ['elder', 'child', 'doctor'] } },
        { path: 'profile', name: 'profile', component: Profile },
        // 不设置 roles：老人、子女、医生和管理员只要登录，都可以使用知识问答。
        { path: 'rag/chat', name: 'rag-chat', component: RagChat },
        { path: 'admin/users', name: 'admin-users', component: AdminUsers, meta: { roles: ['admin'] } },
        { path: 'admin/medicines', name: 'admin-medicines', component: AdminMedicines, meta: { roles: ['admin'] } },
        // 知识文件的上传、启停、重解析和删除只允许管理员操作。
        { path: 'admin/rag', name: 'admin-rag', component: AdminRag, meta: { roles: ['admin'] } },
        { path: 'admin/logs', name: 'admin-logs', component: AdminLogs, meta: { roles: ['admin'] } }
      ]
    },
    { path: '*', redirect: '/home' }
  ]
})

// 功能：在页面切换前统一检查登录状态、强制改密、医生审核和目标角色权限。
router.beforeEach(function (to, from, next) {
  if (to.meta && to.meta.public) {
    next()
    return
  }
  var user = getCurrentUser()
  if (!user) {
    next({ path: '/login', query: { redirect: to.fullPath } })
    return
  }
  if (
    user.mustChangePassword &&
    (to.path !== '/profile' || to.query.forcePassword !== '1')
  ) {
    next({ path: '/profile', query: { forcePassword: '1' } })
    return
  }
  if (user.role === 'elder' && to.path === '/home') {
    next('/dashboard')
    return
  }
  if (
    user.role === 'doctor' &&
    ['/doctor-patients', '/records', '/relations'].indexOf(to.path) !== -1
  ) {
    var doctor = user.doctorProfile || user.doctor_profile || {}
    var auditStatus = doctor.auditStatus || doctor.audit_status || user.doctorAuditStatus || user.auditStatus
    if (['approved', '已通过', 1, true].indexOf(auditStatus) === -1) {
      next('/home')
      return
    }
  }
  var roles = to.meta && to.meta.roles
  if (roles && roles.indexOf(user.role) === -1) {
    next('/home')
    return
  }
  next()
})

export default router
