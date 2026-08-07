<template>
  <div class="page">
    <div class="page-heading">
      <div>
        <h1>药品基础信息</h1>
        <p>维护药品名称、规格、条码和分类值，供用药计划快速带入。</p>
      </div>
      <el-button type="primary" icon="el-icon-plus" @click="openCreate">新增药品</el-button>
    </div>

    <section v-if="categorySummary.length" class="category-strip">
      <button
        v-for="item in categorySummary"
        :key="item.name"
        type="button"
        :class="{ active: filters.category === item.name }"
        @click="toggleCategory(item.name)">
        <span>
          <b>{{ item.name }}</b>
          <small>启用 {{ item.activeCount }} / 共 {{ item.count }}</small>
        </span>
      </button>
    </section>

    <el-card class="section-card" shadow="never">
      <div class="toolbar">
        <el-input v-model.trim="filters.keyword" clearable placeholder="药品名、规格或条码" @keyup.enter.native="loadMedicines"></el-input>
        <el-select v-model="filters.category" clearable filterable placeholder="分类" @change="loadMedicines">
          <el-option v-for="category in categories" :key="category" :label="category" :value="category"></el-option>
        </el-select>
        <el-button type="primary" icon="el-icon-search" @click="loadMedicines">查询</el-button>
        <el-button @click="resetFilters">重置</el-button>
      </div>

      <el-table v-loading="loading" :data="medicines" stripe>
        <el-table-column label="药品名称" min-width="180">
          <template slot-scope="scope"><strong>{{ scope.row.name || scope.row.medicineName || scope.row.medicine_name }}</strong></template>
        </el-table-column>
        <el-table-column label="规格" prop="specification" min-width="140"></el-table-column>
        <el-table-column label="分类" min-width="120">
          <template slot-scope="scope"><el-tag size="mini">{{ scope.row.category || '未分类' }}</el-tag></template>
        </el-table-column>
        <el-table-column label="条码" prop="barcode" min-width="160"></el-table-column>
        <el-table-column label="状态" width="90">
          <template slot-scope="scope">
            <el-tag size="mini" :type="isMedicineActive(scope.row) ? 'success' : 'info'">{{ isMedicineActive(scope.row) ? '启用' : '停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" min-width="150">
          <template slot-scope="scope">{{ displayDateTime(scope.row.updatedAt || scope.row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150">
          <template slot-scope="scope">
            <el-button type="text" @click="openEdit(scope.row)">编辑</el-button>
            <el-button type="text" :class="{ 'danger-text': isMedicineActive(scope.row) }" @click="toggleMedicine(scope.row)">
              {{ isMedicineActive(scope.row) ? '停用' : '启用' }}
            </el-button>
          </template>
        </el-table-column>
      </el-table>
      <div v-if="!loading && !medicines.length" class="empty-note">暂无药品基础信息</div>
    </el-card>

    <el-dialog :title="form.id ? '编辑药品' : '新增药品'" :visible.sync="dialogVisible" width="520px" :close-on-click-modal="false">
      <el-form ref="medicineForm" :model="form" :rules="rules" label-width="86px">
        <el-form-item label="药品名称" prop="name">
          <el-input v-model.trim="form.name" maxlength="100"></el-input>
        </el-form-item>
        <el-form-item label="规格" prop="specification">
          <el-input v-model.trim="form.specification" maxlength="80" placeholder="如 0.5g×24片"></el-input>
        </el-form-item>
        <el-form-item label="分类" prop="category">
          <el-autocomplete
            v-model.trim="form.category"
            class="full-width"
            :fetch-suggestions="suggestCategories"
            placeholder="选择已有分类或输入新分类">
          </el-autocomplete>
          <div class="form-tip">第一版不单建分类表，分类值随药品记录维护。</div>
        </el-form-item>
        <el-form-item label="条码">
          <el-input v-model.trim="form.barcode" maxlength="80" placeholder="药盒 EAN/UPC/Code128 条码"></el-input>
        </el-form-item>
        <el-form-item v-if="form.id" label="状态">
          <el-switch v-model="form.active" active-text="启用" inactive-text="停用"></el-switch>
        </el-form-item>
      </el-form>
      <span slot="footer">
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveMedicine">保存</el-button>
      </span>
    </el-dialog>
  </div>
</template>

<script>
import { get, patch, post } from '@/services/api'
import { displayDateTime, idOf, listFrom } from '@/utils/data'

function blankMedicine () {
  return { id: '', name: '', specification: '', category: '', barcode: '', active: true }
}

export default {
  name: 'AdminMedicines',
  data: function () {
    return {
      medicines: [],
      allMedicines: [],
      categorySummary: [],
      filters: { keyword: '', category: '' },
      loading: false,
      saving: false,
      dialogVisible: false,
      form: blankMedicine(),
      rules: {
        name: [{ required: true, message: '请输入药品名称', trigger: 'blur' }],
        specification: [{ required: true, message: '请输入药品规格', trigger: 'blur' }],
        category: [{ required: true, message: '请输入药品分类', trigger: 'blur' }]
      }
    }
  },
  computed: {
    categories: function () {
      return this.categorySummary.map(function (item) { return item.name })
    }
  },
  created: function () {
    this.loadMedicines()
  },
  methods: {
    displayDateTime: displayDateTime,
    isMedicineActive: function (item) {
      var value = typeof item.active !== 'undefined' ? item.active : item.status
      return [true, 1, '1', 'active', 'enabled', '启用', undefined, null].indexOf(value) !== -1
    },
    loadMedicines: function () {
      this.loading = true
      this.loadCategorySummary()
      get('/admin/medicines', {
        search: this.filters.keyword,
        category: this.filters.category
      }).then(function (data) {
        var rows = listFrom(data, ['medicines', 'items'])
        this.medicines = rows
        if (!this.filters.keyword && !this.filters.category) this.allMedicines = rows.slice()
        else if (!this.allMedicines.length) this.allMedicines = rows.slice()
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.loading = false
      }.bind(this))
    },
    loadCategorySummary: function () {
      get('/admin/medicine-categories').then(function (data) {
        this.categorySummary = listFrom(data, ['categories', 'items']).map(function (item) {
          return {
            name: item.category || item.name || '未分类',
            count: Number(item.medicineCount || item.medicine_count || item.count || 0),
            activeCount: Number(item.activeCount || item.active_count || 0)
          }
        })
      }.bind(this)).catch(function (error) {
        this.$message.error('分类汇总加载失败：' + error.message)
      }.bind(this))
    },
    resetFilters: function () {
      this.filters = { keyword: '', category: '' }
      this.loadMedicines()
    },
    toggleCategory: function (category) {
      this.filters.category = this.filters.category === category ? '' : category
      this.loadMedicines()
    },
    openCreate: function () {
      this.form = blankMedicine()
      this.dialogVisible = true
    },
    openEdit: function (item) {
      this.form = {
        id: idOf(item),
        name: item.name || item.medicineName || item.medicine_name || '',
        specification: item.specification || item.spec || '',
        category: item.category || '',
        barcode: item.barcode || '',
        active: this.isMedicineActive(item)
      }
      this.dialogVisible = true
    },
    suggestCategories: function (query, callback) {
      callback(this.categories.filter(function (category) {
        return !query || category.toLowerCase().indexOf(query.toLowerCase()) !== -1
      }).map(function (category) { return { value: category } }))
    },
    saveMedicine: function () {
      this.$refs.medicineForm.validate(function (valid) {
        if (!valid) return
        this.saving = true
        var payload = {
          name: this.form.name,
          specification: this.form.specification,
          category: this.form.category,
          barcode: this.form.barcode || null
        }
        if (this.form.id) payload.status = this.form.active ? 'active' : 'inactive'
        var request = this.form.id ? patch('/admin/medicines/' + this.form.id, payload) : post('/admin/medicines', payload)
        request.then(function () {
          this.$message.success(this.form.id ? '药品信息已更新' : '药品已添加')
          this.dialogVisible = false
          this.filters = { keyword: '', category: '' }
          this.loadMedicines()
        }.bind(this)).catch(function (error) {
          this.$message.error(error.message)
        }.bind(this)).finally(function () {
          this.saving = false
        }.bind(this))
      }.bind(this))
    },
    toggleMedicine: function (item) {
      var payload = {
        status: this.isMedicineActive(item) ? 'inactive' : 'active'
      }
      patch('/admin/medicines/' + idOf(item), payload).then(function () {
        this.$message.success(payload.status === 'active' ? '药品已启用' : '药品已停用')
        this.loadMedicines()
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this))
    }
  }
}
</script>

<style scoped>
.category-strip {
  display: flex;
  gap: 10px;
  margin-bottom: 16px;
  overflow-x: auto;
  padding-bottom: 4px;
}

.category-strip button {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 10px;
  padding: 9px 13px;
  border: 1px solid #dce8e2;
  border-radius: 999px;
  color: #49665c;
  background: #fff;
  cursor: pointer;
}

.category-strip button span,
.category-strip button b,
.category-strip button small {
  display: block;
}

.category-strip button small {
  margin-top: 3px;
  color: inherit;
  font-size: 10px;
  opacity: .76;
}

.category-strip button.active {
  color: #fff;
  border-color: #24755d;
  background: #24755d;
}

.category-strip strong {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 22px;
  height: 22px;
  padding: 0 5px;
  border-radius: 11px;
  background: rgba(0,0,0,.08);
  font-size: 11px;
}

.full-width {
  width: 100%;
}

.danger-text {
  color: #c2413a;
}
</style>
