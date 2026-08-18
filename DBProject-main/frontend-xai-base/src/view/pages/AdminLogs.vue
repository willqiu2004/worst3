<template>
  <div class="page">
    <div class="page-heading">
      <div>
        <h1>关键操作日志</h1>
        <p>用中文记录谁在什么时间做了什么，点击记录可查看完整详情。</p>
      </div>
      <el-button icon="el-icon-refresh" :loading="loading" @click="loadLogs">刷新</el-button>
    </div>

    <el-card class="section-card" shadow="never">
      <div class="toolbar">
        <el-input v-model.trim="filters.search" clearable placeholder="搜索操作人、药品、医生或文件" @keyup.enter.native="search"></el-input>
        <el-button type="primary" icon="el-icon-search" @click="search">查询</el-button>
        <el-button @click="reset">重置</el-button>
      </div>

      <el-table v-loading="loading" :data="logs" stripe @row-click="openDetail">
        <el-table-column label="时间" min-width="155">
          <template slot-scope="scope">{{ displayDateTime(scope.row.createdAt || scope.row.created_at || scope.row.time) }}</template>
        </el-table-column>
        <el-table-column label="操作人" min-width="120">
          <template slot-scope="scope">
            <strong>{{ scope.row.userName || scope.row.user_name || scope.row.operatorName || '-' }}</strong>
            <div class="table-sub">{{ roleText(scope.row.role) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="业务类型" width="120">
          <template slot-scope="scope">{{ moduleText(scope.row.targetType || scope.row.target_type) }}</template>
        </el-table-column>
        <el-table-column label="操作记录" min-width="260">
          <template slot-scope="scope"><strong>{{ actorSentence(scope.row) }}</strong></template>
        </el-table-column>
        <el-table-column label="详情" min-width="260" show-overflow-tooltip>
          <template slot-scope="scope">{{ scope.row.detail || scope.row.content || scope.row.description || '-' }}</template>
        </el-table-column>
        <el-table-column label="查看" width="80">
          <template slot-scope="scope"><el-button type="text" @click.stop="openDetail(scope.row)">详情</el-button></template>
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
    <el-dialog title="操作日志详情" :visible.sync="detailVisible" width="560px">
      <div v-if="selectedLog" class="log-detail">
        <h3>{{ actorSentence(selectedLog) }}</h3>
        <p><span>操作时间</span>{{ displayDateTime(selectedLog.createdAt || selectedLog.created_at) }}</p>
        <p><span>业务类型</span>{{ moduleText(selectedLog.targetType || selectedLog.target_type) }}</p>
        <p><span>详细内容</span>{{ selectedLog.detail || '-' }}</p>
        <p><span>操作来源</span>{{ selectedLog.ipAddress || selectedLog.ip_address || '系统内部' }}</p>
        <p v-if="selectedLog.targetId || selectedLog.target_id"><span>记录编号</span>{{ selectedLog.targetId || selectedLog.target_id }}</p>
      </div>
      <span slot="footer"><el-button type="primary" @click="detailVisible = false">关闭</el-button></span>
    </el-dialog>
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
      filters: { search: '' },
      loading: false,
      detailVisible: false,
      selectedLog: null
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
      this.filters = { search: '' }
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
        doctorPatientRelation: '医患关系',
        '用户账号': '用户账号',
        '医生审核': '医生审核',
        '药品信息': '药品信息',
        'RAG 知识库': 'RAG 知识库',
        '个人资料': '个人资料',
        '账号安全': '账号安全'
      }[module] || module || '-'
    },
    roleText: function (role) {
      return { elder: '老人', child: '子女', doctor: '医生', admin: '管理员' }[role] || role || ''
    },
    actorSentence: function (log) {
      var name = log.userName || log.user_name || log.operatorName || '系统'
      var role = this.roleText(log.role)
      var actor = role ? role + '“' + name + '”' : name
      return actor + (log.action || log.operation || '完成了一项操作')
    },
    openDetail: function (log) {
      this.selectedLog = log
      this.detailVisible = true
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
.el-table { cursor: pointer; }
.log-detail h3 { margin-top: 0; line-height: 1.6; }
.log-detail p { display: flex; margin: 12px 0; line-height: 1.7; }
.log-detail p span { flex: 0 0 90px; color: #697a73; }
</style>
