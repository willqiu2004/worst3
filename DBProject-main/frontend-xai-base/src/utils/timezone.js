// 后端当前把无时区的 DATETIME 按平台业务时区写入和返回。
// 前端选择只改变当前浏览器的显示与“今天”视角，不修改后端全局时区。
export const BACKEND_TIMEZONE = 'Australia/Sydney'
export const DEFAULT_TIMEZONE = 'Australia/Sydney'
export const TIMEZONE_STORAGE_KEY = 'smart_medbox_timezone'

export const TIMEZONE_OPTIONS = [
  { label: '悉尼', detail: 'Australia/Sydney', value: 'Australia/Sydney' },
  { label: '上海', detail: 'Asia/Shanghai', value: 'Asia/Shanghai' }
]

var formatterCache = {}

function isAllowedTimezone (timezone) {
  return TIMEZONE_OPTIONS.some(function (item) { return item.value === timezone })
}

function formatter (timezone, options, cacheKey) {
  var key = timezone + '|' + cacheKey
  if (!formatterCache[key]) {
    formatterCache[key] = new Intl.DateTimeFormat('en-CA', Object.assign({
      timeZone: timezone,
      hourCycle: 'h23'
    }, options))
  }
  return formatterCache[key]
}

function partsObject (date, timezone, includeTime) {
  var options = {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit'
  }
  if (includeTime) {
    options.hour = '2-digit'
    options.minute = '2-digit'
    options.second = '2-digit'
  }
  var result = {}
  formatter(timezone, options, includeTime ? 'datetime' : 'date')
    .formatToParts(date)
    .forEach(function (part) {
      if (part.type !== 'literal') result[part.type] = part.value
    })
  return result
}

function timezoneOffsetMilliseconds (date, timezone) {
  var parts = partsObject(date, timezone, true)
  var displayedAsUtc = Date.UTC(
    Number(parts.year),
    Number(parts.month) - 1,
    Number(parts.day),
    Number(parts.hour),
    Number(parts.minute),
    Number(parts.second)
  )
  return displayedAsUtc - Math.floor(date.getTime() / 1000) * 1000
}

// 将后端的“悉尼墙上时间”转换成真正时间点，再显示到用户选择的时区。
// 两次计算 offset 可以覆盖悉尼夏令时切换附近的时间。
export function parseBackendDateTime (value) {
  if (value instanceof Date) return value
  var text = String(value || '').trim()
  var match = text.match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?$/)
  if (!match) {
    var parsed = new Date(text)
    return Number.isNaN(parsed.getTime()) ? null : parsed
  }
  var wallClock = Date.UTC(
    Number(match[1]),
    Number(match[2]) - 1,
    Number(match[3]),
    Number(match[4]),
    Number(match[5]),
    Number(match[6] || 0)
  )
  var estimate = new Date(wallClock)
  var instant = new Date(wallClock - timezoneOffsetMilliseconds(estimate, BACKEND_TIMEZONE))
  return new Date(wallClock - timezoneOffsetMilliseconds(instant, BACKEND_TIMEZONE))
}

export function getTimezone () {
  var stored = window.localStorage.getItem(TIMEZONE_STORAGE_KEY)
  return isAllowedTimezone(stored) ? stored : DEFAULT_TIMEZONE
}

export function setTimezone (timezone) {
  var selected = isAllowedTimezone(timezone) ? timezone : DEFAULT_TIMEZONE
  window.localStorage.setItem(TIMEZONE_STORAGE_KEY, selected)
  window.dispatchEvent(new CustomEvent('medbox-timezone-changed', {
    detail: { timezone: selected }
  }))
  return selected
}

export function timezoneLabel (timezone) {
  var selected = timezone || getTimezone()
  var option = TIMEZONE_OPTIONS.find(function (item) { return item.value === selected })
  return option ? option.label : selected
}

export function todayInTimezone (timezone) {
  var parts = partsObject(new Date(), timezone || getTimezone(), false)
  return parts.year + '-' + parts.month + '-' + parts.day
}

export function calendarDateInTimezone (timezone) {
  var parts = partsObject(new Date(), timezone || getTimezone(), false)
  return new Date(Number(parts.year), Number(parts.month) - 1, Number(parts.day))
}

export function hourInTimezone (timezone) {
  return Number(partsObject(new Date(), timezone || getTimezone(), true).hour)
}

export function formatCurrentDate (timezone) {
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: timezone || getTimezone(),
    year: 'numeric',
    month: 'long',
    day: 'numeric',
    weekday: 'short'
  }).format(new Date())
}

export function formatBackendDateTime (value, timezone) {
  if (!value) return '-'
  var date = parseBackendDateTime(value)
  if (!date) return String(value).replace('T', ' ').slice(0, 16)
  var parts = partsObject(date, timezone || getTimezone(), true)
  return parts.year + '-' + parts.month + '-' + parts.day + ' ' + parts.hour + ':' + parts.minute
}

export function formatBackendTime (value, timezone) {
  if (!value) return '--:--'
  var date = parseBackendDateTime(value)
  if (!date) {
    var text = String(value)
    if (text.indexOf('T') !== -1) return text.split('T')[1].slice(0, 5)
    if (text.indexOf(' ') !== -1) return text.split(' ')[1].slice(0, 5)
    return text.slice(0, 5) || '--:--'
  }
  var parts = partsObject(date, timezone || getTimezone(), true)
  return parts.hour + ':' + parts.minute
}
