export function listFrom (value, keys) {
  if (Array.isArray(value)) return value
  if (!value || typeof value !== 'object') return []
  var candidates = keys || ['items', 'list', 'records', 'rows']
  for (var i = 0; i < candidates.length; i += 1) {
    if (Array.isArray(value[candidates[i]])) return value[candidates[i]]
  }
  return []
}

export function idOf (item) {
  if (!item) return ''
  return item.id || item.userId || item.planId || item.taskId || item.relationId || item.medicineId || item.notificationId
}

export function todayText () {
  return todayInTimezone(getTimezone())
}

export function monthText (date) {
  var value = date || new Date()
  return value.getFullYear() + '-' + String(value.getMonth() + 1).padStart(2, '0')
}

export function displayDateTime (value) {
  return formatBackendDateTime(value, getTimezone())
}

export function percentText (value) {
  if (value === null || typeof value === 'undefined' || value === '') return '0%'
  var number = Number(value)
  if (!Number.isFinite(number)) number = 0
  return Math.round(number * 10) / 10 + '%'
}
import { formatBackendDateTime, getTimezone, todayInTimezone } from '@/utils/timezone'
