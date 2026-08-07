<template>
  <section class="page-stack">
    <!-- 管理员在这里查看资料的解析状态、分块数和启用状态。 -->
    <div class="page-heading">
      <div>
        <h1>RAG 知识库管理</h1>
        <p>上传并审核用药资料。只有“解析成功”且“已启用”的文件会参与问答。</p>
      </div>
      <el-button type="primary" icon="el-icon-upload2" @click="openUpload">上传资料</el-button>
    </div>

    <el-card shadow="never">
      <div class="filters">
        <el-input
          v-model.trim="filters.search"
          clearable
          prefix-icon="el-icon-search"
          placeholder="搜索药品、文件名或来源"
          @keyup.enter.native="loadDocuments" />
        <el-select v-model="filters.status" clearable placeholder="全部状态" @change="loadDocuments">
          <el-option label="解析成功" value="SUCCESS"></el-option>
          <el-option label="解析失败" value="FAILED"></el-option>
          <el-option label="已启用" value="enabled"></el-option>
          <el-option label="已停用" value="disabled"></el-option>
        </el-select>
        <el-button icon="el-icon-search" @click="searchDocuments">查询</el-button>
      </div>

      <el-table v-loading="loading" :data="documents" stripe>
        <el-table-column label="资料" min-width="210">
          <template slot-scope="scope">
            <strong>{{ scope.row.documentName }}</strong>
            <small>{{ scope.row.originalFileName }}</small>
          </template>
        </el-table-column>
        <el-table-column label="药品 / 类型" min-width="180">
          <template slot-scope="scope">
            <span>{{ scope.row.medicineName }}</span>
            <small>{{ scope.row.documentType }}</small>
          </template>
        </el-table-column>
        <el-table-column label="文件" width="105">
          <template slot-scope="scope">
            <span>{{ String(scope.row.fileType || '').toUpperCase() }}</span>
            <small>{{ formatBytes(scope.row.fileSize) }}</small>
          </template>
        </el-table-column>
        <el-table-column label="来源 / 版本" min-width="160">
          <template slot-scope="scope">
            <span>{{ scope.row.source }}</span>
            <small>{{ scope.row.version || '未标注版本' }}</small>
          </template>
        </el-table-column>
        <el-table-column label="解析状态" width="125">
          <template slot-scope="scope">
            <el-tooltip :disabled="!scope.row.parseError" :content="scope.row.parseError || ''" placement="top">
              <el-tag :type="parseTag(scope.row.parseStatus)">{{ parseLabel(scope.row.parseStatus) }}</el-tag>
            </el-tooltip>
            <small>{{ scope.row.chunkCount || 0 }} 个分块</small>
          </template>
        </el-table-column>
        <el-table-column label="启用" width="80">
          <template slot-scope="scope">
            <el-tag :type="scope.row.enabled ? 'success' : 'info'" size="small">
              {{ scope.row.enabled ? '已启用' : '已停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="上传信息" min-width="145">
          <template slot-scope="scope">
            <span>{{ scope.row.uploadedByName || '原管理员已删除' }}</span>
            <small>{{ scope.row.createdAt }}</small>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="225" fixed="right">
          <template slot-scope="scope">
            <el-button
              v-if="scope.row.parseStatus === 'SUCCESS' && !scope.row.enabled"
              type="text"
              @click="setEnabled(scope.row, true)">启用</el-button>
            <el-button v-if="scope.row.enabled" type="text" @click="setEnabled(scope.row, false)">停用</el-button>
            <el-button type="text" @click="reparse(scope.row)">重新解析</el-button>
            <el-button class="danger-text" type="text" @click="remove(scope.row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-pagination
        v-if="total > pageSize"
        class="pagination"
        background
        layout="prev, pager, next, total"
        :current-page.sync="page"
        :page-size="pageSize"
        :total="total"
        @current-change="loadDocuments" />
    </el-card>

    <!-- 上传表单使用 multipart/form-data；上传成功只代表已解析，不会自动启用。 -->
    <el-dialog
      title="上传用药知识资料"
      :visible.sync="uploadVisible"
      width="620px"
      :close-on-click-modal="false">
      <el-alert
        title="上传后会立即解析，但不会自动启用；请确认来源和内容后再启用。"
        type="warning"
        :closable="false"
        show-icon />
      <el-form ref="uploadForm" class="upload-form" :model="form" :rules="rules" label-width="100px">
        <el-form-item label="文件" required>
          <input ref="fileInput" class="native-file" type="file" accept=".pdf,.docx,.txt" @change="chooseFile">
          <small class="field-help">支持 PDF、DOCX、UTF-8 TXT，最大 20 MB</small>
        </el-form-item>
        <el-form-item label="资料名称" prop="documentName">
          <el-input v-model.trim="form.documentName" maxlength="200"></el-input>
        </el-form-item>
        <el-form-item label="对应药品" prop="medicineName">
          <el-select
            v-model="form.medicineName"
            filterable
            allow-create
            default-first-option
            placeholder="选择或输入药品通用名称"
            @change="medicineChanged">
            <el-option v-for="item in medicines" :key="item.id" :label="item.name" :value="item.name"></el-option>
          </el-select>
        </el-form-item>
        <el-form-item label="资料类型" prop="documentType">
          <el-select v-model="form.documentType" placeholder="请选择">
            <el-option v-for="item in documentTypes" :key="item" :label="item" :value="item"></el-option>
          </el-select>
        </el-form-item>
        <el-form-item label="资料来源" prop="source">
          <el-input v-model.trim="form.source" maxlength="255" placeholder="例如：药品生产企业说明书"></el-input>
        </el-form-item>
        <el-form-item label="资料版本">
          <el-input v-model.trim="form.version" maxlength="50" placeholder="例如：2026-01"></el-input>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model.trim="form.remark" type="textarea" :rows="3" maxlength="500" show-word-limit></el-input>
        </el-form-item>
      </el-form>
      <span slot="footer">
        <el-button :disabled="uploading" @click="uploadVisible = false">取消</el-button>
        <el-button type="primary" :loading="uploading" @click="submitUpload">上传并解析</el-button>
      </span>
    </el-dialog>
  </section>
</template>

<script>
import { del, get, post, put, upload } from '@/services/api'

// 功能：返回全新的上传表单，避免上一次选择的 File 或元数据残留。
function emptyForm () {
  return {
    file: null,
    documentName: '',
    medicineId: '',
    medicineName: '',
    documentType: '',
    source: '',
    version: '',
    remark: ''
  }
}

export default {
  name: 'AdminRag',
  // 功能：创建知识库管理页的列表、筛选、分页、上传表单和加载状态。
  data: function () {
    return {
      loading: false,
      uploading: false,
      uploadVisible: false,
      documents: [],
      medicines: [],
      page: 1,
      pageSize: 20,
      total: 0,
      filters: { search: '', status: '' },
      form: emptyForm(),
      documentTypes: [
        '药品说明书', '用药指南', '药物相互作用资料', '不良反应资料',
        '特殊人群用药资料', '漏服或误服处理资料', '其他'
      ],
      rules: {
        documentName: [{ required: true, message: '请输入资料名称', trigger: 'blur' }],
        medicineName: [{ required: true, message: '请选择或输入对应药品', trigger: 'change' }],
        documentType: [{ required: true, message: '请选择资料类型', trigger: 'change' }],
        source: [{ required: true, message: '请输入资料来源', trigger: 'blur' }]
      }
    }
  },
  // 功能：页面创建时加载知识文件列表和可关联的基础药品。
  created: function () {
    // 页面进入后并行准备知识文档列表和“关联基础药品”的候选项。
    this.loadDocuments()
    get('/admin/medicines', { status: 'active' }).then(function (items) {
      // 功能：把管理员药品接口返回值转换成下拉框可使用的数组。
      this.medicines = Array.isArray(items) ? items : []
    }.bind(this)).catch(function () {
      // 功能：药品候选加载失败时保持空数组，不阻塞知识文件列表操作。
    })
  },
  methods: {
    // 功能：按当前分页和筛选条件加载知识文件列表。
    loadDocuments: function () {
      // 后端按 page/pageSize 分页，并支持搜索文件名、药品、来源和解析/启停状态。
      this.loading = true
      return get('/admin/rag/documents', {
        page: this.page,
        pageSize: this.pageSize,
        search: this.filters.search,
        status: this.filters.status
      }).then(function (data) {
        // 功能：把分页响应中的记录和总数写入页面状态。
        this.documents = data.items || []
        this.total = data.total || 0
      }.bind(this)).catch(function (error) {
        // 功能：向管理员展示列表加载失败原因。
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        // 功能：无论请求成功或失败都结束表格加载状态。
        this.loading = false
      }.bind(this))
    },
    // 功能：重置到第一页并按新的搜索条件重新加载列表。
    searchDocuments: function () {
      // 修改筛选条件后从第一页开始，避免旧页码超过新结果总页数。
      this.page = 1
      this.loadDocuments()
    },
    // 功能：重置上传表单、校验状态和原生文件框后打开弹窗。
    openUpload: function () {
      // 清空 Element 表单校验状态和原生 file input；浏览器不允许直接给文件框赋值。
      this.form = emptyForm()
      this.uploadVisible = true
      this.$nextTick(function () {
        // 功能：等待弹窗 DOM 渲染后清除 Element 校验和浏览器文件框内容。
        if (this.$refs.uploadForm) this.$refs.uploadForm.clearValidate()
        if (this.$refs.fileInput) this.$refs.fileInput.value = ''
      })
    },
    // 功能：保存用户选择的 File，并在资料名为空时用文件名自动填充。
    chooseFile: function (event) {
      // File 对象只保存在当前页面内，真正提交时再装入 FormData。
      var files = event.target.files || []
      this.form.file = files[0] || null
      if (this.form.file && !this.form.documentName) {
        this.form.documentName = this.form.file.name.replace(/\.[^.]+$/, '')
      }
    },
    // 功能：根据选择的药品名称补充对应 medicineId；手工名称则保持 ID 为空。
    medicineChanged: function (name) {
      // 选择基础药品时同时提交 medicineId；手工输入新名称时只提交 medicineName。
      var match = this.medicines.find(function (item) {
        // 功能：在已启用的基础药品中找到名称完全一致的记录。
        return item.name === name
      })
      this.form.medicineId = match ? match.id : ''
    },
    // 功能：校验上传表单，构造 FormData，并等待后端完成解析和向量化。
    submitUpload: function () {
      this.$refs.uploadForm.validate(function (valid) {
        // 功能：只在 Element 表单规则全部通过后继续上传。
        if (!valid) return
        if (!this.form.file) {
          this.$message.warning('请选择要上传的文件')
          return
        }
        // 文件上传不能走全局 application/json，需要构建 multipart/form-data。
        var body = new FormData()
        body.append('file', this.form.file)
        var textKeys = ['documentName', 'medicineName', 'documentType', 'source', 'version', 'remark']
        textKeys.forEach(function (key) {
          // 功能：把每个文本元数据字段追加到 multipart 请求体。
          body.append(key, this.form[key] || '')
        }.bind(this))
        if (this.form.medicineId) body.append('medicineId', this.form.medicineId)
        this.uploading = true
        // 后端当前采用同步入库：该 Promise 完成时，解析、分块和向量写入已经结束。
        upload('/admin/rag/documents', body).then(function (document) {
          // 功能：根据 parseStatus 展示结果，并关闭弹窗和刷新列表。
          this.uploadVisible = false
          if (document.parseStatus === 'SUCCESS') this.$message.success('上传并解析成功，请确认后启用')
          else this.$message.warning(document.parseError || '文件解析失败，可修正后重新解析')
          this.loadDocuments()
        }.bind(this)).catch(function (error) {
          // 功能：展示文件验证、重复文件或服务端解析等上传错误。
          this.$message.error(error.message)
        }.bind(this)).finally(function () {
          // 功能：无论结果如何都恢复上传按钮。
          this.uploading = false
        }.bind(this))
      }.bind(this))
    },
    // 功能：切换知识文件是否允许参与问答检索。
    setEnabled: function (row, enabled) {
      // 启用只改变检索资格，不重新解析；只有 SUCCESS 文档会显示/允许启用。
      put('/admin/rag/documents/' + row.id + '/' + (enabled ? 'enable' : 'disable')).then(function () {
        // 功能：启停成功后提示管理员并重新读取服务端状态。
        this.$message.success(enabled ? '资料已启用' : '资料已停用')
        this.loadDocuments()
      }.bind(this)).catch(function (error) {
        // 功能：展示解析状态不允许启用等业务错误。
        this.$message.error(error.message)
      }.bind(this))
    },
    // 功能：确认后让后端从原始文件替换旧分块和旧向量。
    reparse: function (row) {
      // 原始文件仍保存在后端，因此重解析不需要管理员重新选择本地文件。
      this.$confirm('重新解析会替换该文件已有的文本分块和向量，是否继续？', '重新解析', { type: 'warning' }).then(function () {
        // 功能：管理员确认后进入加载状态并发起重解析请求。
        this.loading = true
        return post('/admin/rag/documents/' + row.id + '/reparse')
      }.bind(this)).then(function (document) {
        // 功能：根据新的解析状态展示结果并刷新文档列表。
        if (document.parseStatus === 'SUCCESS') this.$message.success('重新解析成功')
        else this.$message.warning(document.parseError || '重新解析失败')
        this.loadDocuments()
      }.bind(this)).catch(function (error) {
        // 功能：忽略主动取消弹窗，仅展示真实重解析错误。
        if (error !== 'cancel' && error !== 'close') this.$message.error(error.message || '操作失败')
      }.bind(this)).finally(function () {
        // 功能：结束重新解析的页面加载状态。
        this.loading = false
      }.bind(this))
    },
    // 功能：确认后彻底删除知识文件、文本分块、向量和磁盘原文件。
    remove: function (row) {
      // 删除会同时清理数据库记录、Chroma 向量和后端磁盘中的原始文件。
      this.$confirm('删除后将同时移除原始文件、文本分块和向量数据，且不可恢复。', '删除知识文件', { type: 'error' }).then(function () {
        // 功能：管理员确认危险操作后调用删除接口。
        return del('/admin/rag/documents/' + row.id)
      }).then(function () {
        // 功能：删除成功后提示并刷新列表。
        this.$message.success('知识文件已删除')
        this.loadDocuments()
      }.bind(this)).catch(function (error) {
        // 功能：忽略主动取消，仅展示真实删除错误。
        if (error !== 'cancel' && error !== 'close') this.$message.error(error.message || '删除失败')
      }.bind(this))
    },
    // 功能：把后端解析状态代码转换成中文标签。
    parseLabel: function (status) {
      return { PENDING: '待解析', PROCESSING: '解析中', SUCCESS: '解析成功', FAILED: '解析失败' }[status] || status
    },
    // 功能：把后端解析状态代码转换成 Element 标签颜色类型。
    parseTag: function (status) {
      return { PENDING: 'info', PROCESSING: 'warning', SUCCESS: 'success', FAILED: 'danger' }[status] || 'info'
    },
    // 功能：把字节数转换成适合表格展示的 B、KB 或 MB 文本。
    formatBytes: function (bytes) {
      var value = Number(bytes || 0)
      if (value < 1024) return value + ' B'
      if (value < 1024 * 1024) return (value / 1024).toFixed(1) + ' KB'
      return (value / 1024 / 1024).toFixed(1) + ' MB'
    }
  }
}
</script>

<style scoped>
.page-stack { display: grid; gap: 18px; }
.page-heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 18px; }
.page-heading h1 { margin: 0; color: #20312b; font-size: 25px; }
.page-heading p { margin: 7px 0 0; color: #718078; }
.filters { display: grid; grid-template-columns: minmax(240px, 1fr) 180px auto; gap: 12px; margin-bottom: 18px; }
.el-table strong, .el-table small, .el-table span { display: block; }
.el-table small { margin-top: 5px; color: #89958f; }
.danger-text { color: #e15353; }
.pagination { margin-top: 20px; text-align: right; }
.upload-form { margin-top: 20px; }
.upload-form .el-select { width: 100%; }
.native-file { display: block; max-width: 100%; padding: 8px; border: 1px dashed #bdd3c9; border-radius: 6px; background: #f7faf8; }
.field-help { display: block; margin-top: 6px; color: #8a9791; }
@media (max-width: 760px) {
  .page-heading { align-items: stretch; flex-direction: column; }
  .filters { grid-template-columns: 1fr; }
}
</style>
