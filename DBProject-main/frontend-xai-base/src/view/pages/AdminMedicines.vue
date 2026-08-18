<template>
  <div class="page">
    <div class="page-heading">
      <div>
        <h1>药品种类与规格</h1>
        <p>维护药品名称、分类和多个规格尺寸，扫码信息仅用于系统内部匹配。</p>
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
      <BarcodeScanner v-model="scanCode" class="admin-scanner" @detected="handleScan"></BarcodeScanner>
      <el-alert v-if="scanNotice" :title="scanNotice" :type="scanMatched ? 'success' : 'warning'" :closable="false" show-icon></el-alert>
      <div class="toolbar">
        <el-input v-model.trim="filters.keyword" clearable placeholder="药品名称或规格" @keyup.enter.native="loadMedicines"></el-input>
        <el-select v-model="filters.category" clearable filterable placeholder="分类" @change="loadMedicines">
          <el-option v-for="category in categories" :key="category" :label="category" :value="category"></el-option>
        </el-select>
        <el-button type="primary" icon="el-icon-search" @click="loadMedicines">查询</el-button>
        <el-button @click="resetFilters">重置</el-button>
      </div>

      <el-table v-loading="loading" :data="medicines" stripe :span-method="mergeMedicineCells">
        <el-table-column label="药品名称" min-width="180">
          <template slot-scope="scope"><strong>{{ scope.row.name || scope.row.medicineName || scope.row.medicine_name }}</strong></template>
        </el-table-column>
        <el-table-column label="规格" prop="specification" min-width="140"></el-table-column>
        <el-table-column label="分类" min-width="120">
          <template slot-scope="scope"><el-tag size="mini">{{ scope.row.category || '未分类' }}</el-tag></template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template slot-scope="scope">
            <el-tag size="mini" :type="isMedicineActive(scope.row) ? 'success' : 'info'">{{ isMedicineActive(scope.row) ? '启用' : '停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="210">
          <template slot-scope="scope">
            <el-button type="text" @click="openEdit(scope.row)">编辑</el-button>
            <el-button type="text" :class="{ 'danger-text': isMedicineActive(scope.row) }" @click="toggleMedicine(scope.row)">
              {{ isMedicineActive(scope.row) ? '停用' : '启用' }}
            </el-button>
            <el-button type="text" class="danger-text" @click="removeMedicine(scope.row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div v-if="!loading && !medicines.length" class="empty-note">暂无药品基础信息</div>
    </el-card>

    <el-card class="section-card" shadow="never">
      <div slot="header" class="card-title">
        <span>同服禁忌与相互作用</span>
        <el-button type="primary" size="small" icon="el-icon-plus" @click="openInteraction">新增规则</el-button>
      </div>
      <el-table :data="interactions" stripe>
        <el-table-column label="药品 A" min-width="180"><template slot-scope="scope">{{ interactionMedicine(scope.row, 'a') }}</template></el-table-column>
        <el-table-column label="药品 B" min-width="180"><template slot-scope="scope">{{ interactionMedicine(scope.row, 'b') }}</template></el-table-column>
        <el-table-column label="风险等级" width="110"><template slot-scope="scope"><el-tag :type="scope.row.severity === 'contraindicated' ? 'danger' : 'warning'">{{ scope.row.severity === 'contraindicated' ? '禁止同服' : '谨慎同服' }}</el-tag></template></el-table-column>
        <el-table-column label="说明" prop="description" min-width="240" show-overflow-tooltip></el-table-column>
        <el-table-column label="操作" width="120"><template slot-scope="scope"><el-button type="text" @click="editInteraction(scope.row)">编辑</el-button><el-button type="text" class="danger-text" @click="removeInteraction(scope.row)">删除</el-button></template></el-table-column>
      </el-table>
      <div v-if="!interactions.length" class="empty-note">暂无同服禁忌规则</div>
    </el-card>

    <el-dialog :title="form.id ? '编辑药品规格' : '新增药品种类及规格'" :visible.sync="dialogVisible" width="620px" :close-on-click-modal="false">
      <el-form ref="medicineForm" :model="form" :rules="rules" label-width="86px">
        <el-form-item label="药品名称" prop="name">
          <el-input v-model.trim="form.name" maxlength="100"></el-input>
        </el-form-item>
        <template v-if="form.id">
        <el-form-item label="规格" prop="specification">
          <el-input v-model.trim="form.specification" maxlength="80" placeholder="如 0.5g×24片"></el-input>
        </el-form-item>
        </template>
        <el-form-item label="分类" prop="category">
          <el-autocomplete
            v-model.trim="form.category"
            class="full-width"
            :fetch-suggestions="suggestCategories"
            placeholder="选择已有分类或输入新分类">
          </el-autocomplete>
          <div class="form-tip">第一版不单建分类表，分类值随药品记录维护。</div>
        </el-form-item>
        <div v-if="!form.id" class="variant-editor">
          <div class="variant-heading"><strong>规格尺寸</strong><el-button type="text" icon="el-icon-plus" @click="addVariant">添加规格</el-button></div>
          <div v-for="(variant, index) in form.variants" :key="index" class="variant-row">
            <el-input v-model.trim="variant.specification" maxlength="100" placeholder="规格，如 0.5g×24片"></el-input>
            <el-button type="text" class="danger-text" :disabled="form.variants.length === 1" @click="removeVariant(index)">删除</el-button>
          </div>
          <div class="form-tip">同一药品可一次录入多个规格；同名、同规格不能重复。</div>
        </div>
        <el-form-item v-if="form.id" label="状态">
          <el-switch v-model="form.active" active-text="启用" inactive-text="停用"></el-switch>
        </el-form-item>
      </el-form>
      <span slot="footer">
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveMedicine">保存</el-button>
      </span>
    </el-dialog>
    <el-dialog :title="interactionForm.id ? '编辑同服规则' : '新增同服规则'" :visible.sync="interactionVisible" width="580px">
      <el-form label-width="90px">
        <el-form-item label="药品 A"><el-select v-model="interactionForm.medicineAId" class="full-width" filterable :disabled="Boolean(interactionForm.id)"><el-option v-for="item in allMedicines" :key="item.id" :label="medicineLabel(item)" :value="item.id"></el-option></el-select></el-form-item>
        <el-form-item label="药品 B"><el-select v-model="interactionForm.medicineBId" class="full-width" filterable :disabled="Boolean(interactionForm.id)"><el-option v-for="item in allMedicines" :key="item.id" :label="medicineLabel(item)" :value="item.id"></el-option></el-select></el-form-item>
        <el-form-item label="风险等级"><el-radio-group v-model="interactionForm.severity"><el-radio label="contraindicated">禁止同服</el-radio><el-radio label="caution">谨慎同服</el-radio></el-radio-group></el-form-item>
        <el-form-item label="风险说明"><el-input v-model.trim="interactionForm.description" type="textarea" :rows="4" maxlength="500" show-word-limit placeholder="说明风险、可能后果及处理建议"></el-input></el-form-item>
      </el-form>
      <span slot="footer"><el-button @click="interactionVisible = false">取消</el-button><el-button type="primary" @click="saveInteraction">保存</el-button></span>
    </el-dialog>
  </div>
</template>

<script>
import BarcodeScanner from '@/components/BarcodeScanner'
import { del, get, patch, post } from '@/services/api'
import { idOf, listFrom } from '@/utils/data'

function blankMedicine () {
  return { id: '', name: '', specification: '', category: '', barcode: '', active: true, variants: [{ specification: '', barcode: '' }] }
}

export default {
  name: 'AdminMedicines',
  components: { BarcodeScanner: BarcodeScanner },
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
      scanCode: '',
      scanNotice: '',
      scanMatched: false,
      interactions: [],
      interactionVisible: false,
      interactionForm: { id: '', medicineAId: '', medicineBId: '', severity: 'contraindicated', description: '' },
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
    this.loadInteractions()
  },
  methods: {
    medicineLabel: function (item) { return (item.name || '-') + '（' + (item.specification || '-') + '）' },
    interactionMedicine: function (row, side) { return (row['medicine_' + side + '_name'] || '-') + '（' + (row['medicine_' + side + '_specification'] || '-') + '）' },
    loadInteractions: function () { get('/admin/medicine-interactions').then(function (data) { this.interactions = listFrom(data, ['items']) }.bind(this)).catch(function (error) { this.$message.error(error.message) }.bind(this)) },
    openInteraction: function () { this.interactionForm = { id: '', medicineAId: '', medicineBId: '', severity: 'contraindicated', description: '' }; this.interactionVisible = true },
    editInteraction: function (row) { this.interactionForm = { id: idOf(row), medicineAId: row.medicineAId || row.medicine_a_id, medicineBId: row.medicineBId || row.medicine_b_id, severity: row.severity, description: row.description }; this.interactionVisible = true },
    saveInteraction: function () {
      if (!this.interactionForm.medicineAId || !this.interactionForm.medicineBId || !this.interactionForm.description) { this.$message.warning('请选择两种药品并填写风险说明'); return }
      var payload = { medicineAId: this.interactionForm.medicineAId, medicineBId: this.interactionForm.medicineBId, severity: this.interactionForm.severity, description: this.interactionForm.description }
      var request = this.interactionForm.id ? patch('/admin/medicine-interactions/' + this.interactionForm.id, payload) : post('/admin/medicine-interactions', payload)
      request.then(function () { this.$message.success('同服规则已保存'); this.interactionVisible = false; this.loadInteractions() }.bind(this)).catch(function (error) { this.$message.error(error.message) }.bind(this))
    },
    removeInteraction: function (row) { this.$confirm('确认删除这条同服规则？', '删除规则', { type: 'warning' }).then(function () { return del('/admin/medicine-interactions/' + idOf(row)) }).then(function () { this.$message.success('同服规则已删除'); this.loadInteractions() }.bind(this)).catch(function (error) { if (error && error !== 'cancel' && error !== 'close') this.$message.error(error.message) }.bind(this)) },
    handleScan: function (code) {
      get('/admin/medicines/scan', { code: code }).then(function (data) {
        this.scanMatched = Boolean(data.matched)
        this.scanNotice = data.verificationNotice || ''
        if (data.matched && data.medicine) {
          this.filters.keyword = code
          this.loadMedicines()
          this.$message.success('已找到对应药品规格')
          return
        }
        this.openCreate()
        this.form.variants[0].barcode = code
        this.$message.info('扫码值已带入新规格，请根据药盒和官方批准信息补全资料')
      }.bind(this)).catch(function (error) { this.$message.error(error.message) }.bind(this))
    },
    isMedicineActive: function (item) {
      var value = typeof item.active !== 'undefined' ? item.active : item.status
      return [true, 1, '1', 'active', 'enabled', '启用', undefined, null].indexOf(value) !== -1
    },
    mergeMedicineCells: function (params) {
      if (params.columnIndex !== 0) return
      var current = params.row.name || params.row.medicineName || params.row.medicine_name
      var previous = params.rowIndex > 0 ? (this.medicines[params.rowIndex - 1].name || this.medicines[params.rowIndex - 1].medicineName) : null
      if (current === previous) return { rowspan: 0, colspan: 0 }
      var count = 1
      for (var i = params.rowIndex + 1; i < this.medicines.length; i++) {
        var next = this.medicines[i].name || this.medicines[i].medicineName
        if (next !== current) break
        count++
      }
      return { rowspan: count, colspan: 1 }
    },
    addVariant: function () { if (this.form.variants.length < 30) this.form.variants.push({ specification: '', barcode: '' }) },
    removeVariant: function (index) { if (this.form.variants.length > 1) this.form.variants.splice(index, 1) },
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
        if (!this.form.id) {
          var variants = this.form.variants.filter(function (item) { return item.specification })
          if (!variants.length) { this.$message.warning('请至少填写一个药品规格'); this.saving = false; return }
          payload.variants = variants
        }
        if (this.form.id) payload.status = this.form.active ? 'active' : 'inactive'
        var request = this.form.id ? patch('/admin/medicines/' + this.form.id, payload) : post('/admin/medicine-varieties', payload)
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
    },
    removeMedicine: function (item) {
      var name = item.name || item.medicineName || item.medicine_name || '该药品'
      var specification = item.specification || item.spec || ''
      this.$confirm(
        '确认删除“' + name + (specification ? '（' + specification + '）' : '') + '”？删除后不可恢复，关联的同服禁忌规则会一并移除，历史用药计划保留药品名称快照。',
        '删除药品',
        { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
      ).then(function () {
        return del('/admin/medicines/' + idOf(item))
      }).then(function () {
        this.$message.success('药品已删除')
        this.loadMedicines()
        this.loadInteractions()
      }.bind(this)).catch(function (error) {
        if (error && error !== 'cancel' && error !== 'close') this.$message.error(error.message)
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
.admin-scanner { margin-bottom: 12px; }
.variant-editor { margin: 4px 0 18px 86px; }
.variant-heading { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.variant-row { display: grid; grid-template-columns: minmax(0, 1fr) 48px; gap: 8px; margin-bottom: 8px; }
</style>
