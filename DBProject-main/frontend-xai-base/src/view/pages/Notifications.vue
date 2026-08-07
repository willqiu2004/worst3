<template>
  <div class="page">
    <div class="page-heading">
      <div>
        <h1>通知与指导</h1>
        <p>集中查看漏服、药品有效期、计划结束、家庭关怀和医生指导。</p>
      </div>
      <el-button :disabled="!unreadItems.length" :loading="markingAll" @click="markAllRead">全部标为已读</el-button>
    </div>

    <el-card class="section-card" shadow="never">
      <div class="toolbar">
        <el-radio-group v-model="filter" size="small">
          <el-radio-button label="all">全部</el-radio-button>
          <el-radio-button label="unread">未读</el-radio-button>
        </el-radio-group>
        <el-button icon="el-icon-refresh" :loading="loading" @click="loadNotifications">刷新</el-button>
      </div>

      <div v-if="!loading && !filteredItems.length" class="empty-note">暂无通知</div>
      <article
        v-for="item in filteredItems"
        :key="notificationId(item)"
        class="notification-row"
        :class="{ unread: !isRead(item) }"
        @click="openNotification(item)">
        <span class="notification-icon" :class="typeTone(item.type)">
          <i :class="typeIcon(item.type)"></i>
        </span>
        <div class="notification-main">
          <div>
            <strong>{{ item.title || typeTitle(item.type) }}</strong>
            <el-tag v-if="!isRead(item)" size="mini" type="danger">未读</el-tag>
          </div>
          <p>{{ item.content || item.message || item.detail }}</p>
          <small>{{ displayDateTime(item.createdAt || item.created_at) }}</small>
        </div>
        <el-button v-if="!isRead(item)" type="text" @click.stop="markRead(item)">标为已读</el-button>
        <i class="el-icon-arrow-right arrow"></i>
      </article>
    </el-card>
  </div>
</template>

<script>
import { get, post } from '@/services/api'
import { displayDateTime, idOf, listFrom } from '@/utils/data'

export default {
  name: 'Notifications',
  data: function () {
    return {
      items: [],
      filter: 'all',
      loading: false,
      markingAll: false
    }
  },
  computed: {
    unreadItems: function () {
      return this.items.filter(function (item) { return !this.isRead(item) }.bind(this))
    },
    filteredItems: function () {
      return this.filter === 'unread' ? this.unreadItems : this.items
    }
  },
  created: function () {
    this.loadNotifications()
  },
  methods: {
    displayDateTime: displayDateTime,
    notificationId: idOf,
    isRead: function (item) {
      return item.status === 'read' || Boolean(item.read || item.isRead || item.is_read || item.readAt || item.read_at)
    },
    loadNotifications: function () {
      this.loading = true
      get('/notifications').then(function (data) {
        this.items = listFrom(data, ['notifications', 'items'])
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.loading = false
      }.bind(this))
    },
    typeTitle: function (type) {
      return {
        missed: '漏服提醒',
        expiry: '药品即将过期',
        plan_end: '计划即将结束',
        care: '家人关怀',
        guidance: '医生用药指导',
        relation: '关系申请',
        binding: '关系申请'
      }[type] || '系统通知'
    },
    typeIcon: function (type) {
      return {
        missed: 'el-icon-warning-outline',
        expiry: 'el-icon-date',
        plan_end: 'el-icon-document',
        care: 'el-icon-chat-heart-square',
        guidance: 'el-icon-chat-dot-round',
        relation: 'el-icon-connection',
        binding: 'el-icon-connection'
      }[type] || 'el-icon-bell'
    },
    typeTone: function (type) {
      return {
        missed: 'red',
        expiry: 'orange',
        plan_end: 'orange',
        care: 'green',
        guidance: 'blue',
        relation: 'purple',
        binding: 'purple'
      }[type] || 'gray'
    },
    markRead: function (item) {
      return post('/notifications/' + this.notificationId(item) + '/read').then(function () {
        this.$set(item, 'read', true)
        window.dispatchEvent(new Event('medbox-notifications-changed'))
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this))
    },
    markAllRead: function () {
      this.markingAll = true
      Promise.all(this.unreadItems.map(function (item) {
        return post('/notifications/' + this.notificationId(item) + '/read').then(function () {
          this.$set(item, 'read', true)
        }.bind(this))
      }.bind(this))).then(function () {
        this.$message.success('全部通知已标为已读')
        window.dispatchEvent(new Event('medbox-notifications-changed'))
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.markingAll = false
      }.bind(this))
    },
    openNotification: function (item) {
      if (!this.isRead(item)) this.markRead(item)
      this.$alert(item.content || item.message || item.detail || '暂无详情', item.title || this.typeTitle(item.type), {
        confirmButtonText: '知道了'
      })
    }
  }
}
</script>

<style scoped>
.notification-row {
  display: flex;
  align-items: center;
  gap: 14px;
  min-height: 92px;
  padding: 14px 10px;
  border-bottom: 1px solid #edf2ef;
  border-radius: 8px;
  cursor: pointer;
}

.notification-row.unread {
  background: #f7fbf9;
}

.notification-icon {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 44px;
  border-radius: 13px;
  font-size: 21px;
}

.notification-icon.red { color: #b6423c; background: #fbeceb; }
.notification-icon.orange { color: #b7680b; background: #fff3df; }
.notification-icon.green { color: #24755d; background: #eaf5f0; }
.notification-icon.blue { color: #2f6f9f; background: #eaf2f8; }
.notification-icon.purple { color: #76549a; background: #f1ebf7; }
.notification-icon.gray { color: #526761; background: #eef2f0; }

.notification-main {
  flex: 1;
  min-width: 0;
}

.notification-main strong {
  margin-right: 8px;
}

.notification-main p {
  overflow: hidden;
  margin: 8px 0;
  color: #53675f;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.notification-main small {
  color: #87958f;
}

.arrow {
  color: #a4b3ad;
}

@media (max-width: 560px) {
  .notification-row {
    align-items: flex-start;
  }
  .notification-row > .el-button {
    display: none;
  }
}
</style>
