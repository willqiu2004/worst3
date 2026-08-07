var USER_KEY = 'smart_medbox_user'

var ROLE_MAP = {
  elder: 'elder',
  patient: 'elder',
  '老人': 'elder',
  '患者': 'elder',
  child: 'child',
  guardian: 'child',
  '子女': 'child',
  '监护人': 'child',
  doctor: 'doctor',
  '医生': 'doctor',
  admin: 'admin',
  administrator: 'admin',
  '管理员': 'admin'
}

export function normalizeRole (role) {
  if (role === null || typeof role === 'undefined') return ''
  var key = String(role).toLowerCase().replace(/^role_/, '')
  return ROLE_MAP[key] || ROLE_MAP[String(role)] || key
}

export function normalizeUser (source) {
  var user = source && source.user ? source.user : source
  if (!user || typeof user !== 'object') return null
  var result = Object.assign({}, user)
  result.role = normalizeRole(user.role || user.roleCode || user.userRole)
  result.id = user.id || user.userId
  result.name = user.name || user.realName || user.nickname || user.phone
  if (user.doctor_profile || user.doctorProfile) {
    result.doctorProfile = user.doctor_profile || user.doctorProfile
  }
  if (Object.prototype.hasOwnProperty.call(user, 'mustChangePassword')) {
    result.mustChangePassword = Boolean(user.mustChangePassword)
  } else if (Object.prototype.hasOwnProperty.call(user, 'must_change_password')) {
    result.mustChangePassword = Boolean(user.must_change_password)
  }
  return result
}

export function getCurrentUser () {
  try {
    var raw = window.localStorage.getItem(USER_KEY)
    return raw ? normalizeUser(JSON.parse(raw)) : null
  } catch (e) {
    return null
  }
}

export function setCurrentUser (source) {
  var user = normalizeUser(source)
  if (user) {
    window.localStorage.setItem(USER_KEY, JSON.stringify(user))
  }
  return user
}

export function clearCurrentUser () {
  window.localStorage.removeItem(USER_KEY)
}

export function roleLabel (role) {
  return {
    elder: '老人 / 患者',
    child: '子女 / 监护人',
    doctor: '社区医生',
    admin: '管理员'
  }[normalizeRole(role)] || '用户'
}
