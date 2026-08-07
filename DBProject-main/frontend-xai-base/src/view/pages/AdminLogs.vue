<template>
  <div class="page">
    <div class="page-heading">
      <div>
        <h1>关键操作日志</h1>
        <p>只读查看账号状态、医生审核、药品维护等关键后台操作。</p>
      </div>
      <el-button icon="el-icon-refresh" :loading="loading" @click="loadLogs">刷新</el-button>
    </div>

    <el-card class="section-card" shadow="never">
      <div class="toolbar">
        <el-input v-model.trim="filters.search" clearable placeholder="接口路径、操作或详情" @keyup.enter.native="search"></el-input>
        <el-select v-model="filters.method" clearable placeholder="请求方式">
          <el-option label="新增 / 操作（POST）" value="POST"></el-option>
          <el-option label="修改（PATCH）" value="PATCH"></el-option>
          <el-option label="停用（DELETE）" value="DELETE"></el-option>
        </el-select>
        <el-button type="primary" icon="el-icon-search" @click="search">查询</el-button>
        <el-button @click="reset">重置</el-button>
      </div>

      <el-table v-loading="loading" :data="logs" stripe>
        <el-table-column label="时间" min-width="155">
          <template slot-scope="scope">{{ displayDateTime(scope.row.createdAt || scope.row.created_at || scope.row.time) }}</template>
        </el-table-column>
        <el-table-column label="操作人" min-width="120">
          <template slot-scope="scope">
            <strong>{{ scope.row.userName || scope.row.user_name || scope.row.operatorName || '-' }}</strong>
            <div class="table-sub">{{ roleText(scope.row.role) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="模块" width="110">
          <template slot-scope="scope">{{ moduleText(scope.row.targetType || scope.row.target_type) }}</template>
        </el-table-column>
        <el-table-column label="操作" min-width="130">
          <template slot-scope="scope">{{ scope.row.action || scope.row.operation || '-' }}</template>
        </el-table-column>
        <el-table-column label="详情" min-width="260" show-overflow-tooltip>
          <template slot-scope="scope">{{ scope.row.detail || scope.row.content || scope.row.description || '-' }}</template>
        </el-table-column>
        <el-table-column label="IP" min-width="120">
          <template slot-scope="scope">{{ scope.row.ipAddress || scope.row.ip_address || '-' }}</template>
        </el-table-column>
      </el-table>
      <div v-if="!loading && !logs.length" class="empty-note">暂无操作日志</div>

      <el-pagination
        v-if="total > pageSize"
        class="pagination"
        background
        layout="prev, pager, next, total"
        :current-page.sync="page"
        :page-size="pageSize"
        :total="total"
        @current-change="loadLogs">
      </el-pagination>
    </el-card>
  </div>
</template>

<script>
import { get } from '@/services/api'
import { displayDateTime, listFrom } from '@/utils/data'

export default {
  name: 'AdminLogs',
  data: function () {
    return {
      logs: [],
      total: 0,
      page: 1,
      pageSize: 20,
      filters: { search: '', method: '' },
      loading: false
    }
  },
  created: function () {
    this.loadLogs()
  },
  methods: {
    displayDateTime: displayDateTime,
    loadLogs: function () {
      this.loading = true
      get('/admin/logs', {
        search: this.filters.search,
        method: this.filters.method,
        page: this.page,
        pageSize: this.pageSize
      }).then(function (data) {
        this.logs = listFrom(data, ['logs', 'items'])
        this.total = Number(data.total || this.logs.length)
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.loading = false
      }.bind(this))
    },
    search: function () {
      this.page = 1
      this.loadLogs()
    },
    reset: function () {
      this.filters = { search: '', method: '' }
      this.page = 1
      this.loadLogs()
    },
    moduleText: function (module) {
      return {
        users: '账号',
        user: '账号',
        doctors: '医生审核',
        doctorProfile: '医生审核',
        doctor_profile: '医生审核',
        medicines: '药品维护',
        medicine: '药品维护',
        plans: '用药计划',
        medicationPlan: '用药计划',
        tasks: '服药任务',
        medicationTask: '服药任务',
        family_relations: '家庭关系',
        familyRelation: '家庭关系',
        doctor_relations: '医患关系',
        doctorPatientRelation: '医患关系'
      }[module] || module || '-'
    },
    roleText: function (role) {
      return { elder: '老人', child: '子女', doctor: '医生', admin: '管理员' }[role] || role || ''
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

.pagination {
  margin-top: 18px;
  text-align: right;
}
</style>
