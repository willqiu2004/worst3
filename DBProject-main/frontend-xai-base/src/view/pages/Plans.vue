<template>
  <div class="page">
    <div class="page-heading">
      <div>
        <h1>用药计划</h1>
        <p>{{ isChild ? '只能为已绑定且已同意关系的老人代录计划。' : '维护药品、剂量和每日服药时点。' }}</p>
      </div>
      <el-button type="primary" icon="el-icon-plus" :disabled="isChild && !selectedElderId" @click="openCreate">新增计划</el-button>
    </div>

    <el-card class="section-card" shadow="never">
      <div class="toolbar">
        <el-select v-if="isChild" v-model="selectedElderId" placeholder="请选择已绑定老人" @change="loadPlans">
          <el-option v-for="elder in elders" :key="elder.id" :label="elder.name + '（' + elder.phone + '）'" :value="elder.id"></el-option>
        </el-select>
        <el-select v-model="statusFilter" placeholder="计划状态" clearable @change="loadPlans">
          <el-option label="有效" value="active"></el-option>
          <el-option label="已停用" value="inactive"></el-option>
          <el-option label="已归档" value="archived"></el-option>
        </el-select>
        <el-button icon="el-icon-refresh" :loading="loading" @click="loadPlans">刷新</el-button>
      </div>

      <el-table v-loading="loading" :data="plans" stripe>
        <el-table-column label="药品" min-width="170">
          <template slot-scope="scope">
            <strong>{{ valueOf(scope.row, 'medicineName', 'medicine_name') }}</strong>
            <div class="table-sub">{{ valueOf(scope.row, 'specification', 'medicineSpecification') || '-' }}</div>
          </template>
        </el-table-column>
        <el-table-column label="每次用量" prop="dose" min-width="100"></el-table-column>
        <el-table-column label="服药时间" min-width="160">
          <template slot-scope="scope">{{ timeText(scope.row) }}</template>
        </el-table-column>
        <el-table-column label="周期" min-width="190">
          <template slot-scope="scope">{{ valueOf(scope.row, 'startDate', 'start_date') }} 至 {{ valueOf(scope.row, 'endDate', 'end_date') }}</template>
        </el-table-column>
        <el-table-column label="餐前/后" width="90">
          <template slot-scope="scope">{{ mealLabel(valueOf(scope.row, 'mealTiming', 'meal_timing')) }}</template>
        </el-table-column>
        <el-table-column label="有效期" min-width="110">
          <template slot-scope="scope">{{ valueOf(scope.row, 'expiryDate', 'expiry_date') || '-' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template slot-scope="scope">
            <el-tag size="mini" :type="planStatusType(scope.row.status)">{{ planStatusLabel(scope.row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" fixed="right" width="190">
          <template slot-scope="scope">
            <el-button v-if="normalizePlanStatus(scope.row.status) !== 'archived'" type="text" @click="openEdit(scope.row)">修改</el-button>
            <el-button v-if="normalizePlanStatus(scope.row.status) === 'active'" type="text" @click="changeStatus(scope.row, 'disable')">停用</el-button>
            <el-button v-if="normalizePlanStatus(scope.row.status) !== 'archived'" type="text" @click="changeStatus(scope.row, 'archive')">归档</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div v-if="!loading && !plans.length" class="empty-note">暂无用药计划</div>
    </el-card>

    <el-dialog :title="editingId ? '修改用药计划' : '新增用药计划'" :visible.sync="dialogVisible" width="720px" :close-on-click-modal="false" @closed="stopEditing">
      <el-form ref="planForm" :model="form" :rules="rules" label-width="98px">
        <el-form-item label="条码录入">
          <barcode-scanner v-model="form.barcode" @detected="lookupBarcode"></barcode-scanner>
        </el-form-item>

        <div class="form-grid">
          <el-form-item label="药品名称" prop="medicineName">
            <el-autocomplete
              v-model.trim="form.medicineName"
              class="full-width"
              :fetch-suggestions="searchMedicines"
              value-key="name"
              placeholder="可手工输入"
              @select="selectMedicine">
            </el-autocomplete>
          </el-form-item>
          <el-form-item label="规格" prop="specification">
            <el-input v-model.trim="form.specification" maxlength="80" placeholder="如 0.5g×24片"></el-input>
          </el-form-item>
          <el-form-item label="每次用量" prop="dose">
            <el-input v-model.trim="form.dose" maxlength="40" placeholder="如 1片 / 5ml"></el-input>
          </el-form-item>
          <el-form-item label="餐前/餐后" prop="mealTiming">
            <el-radio-group v-model="form.mealTiming">
              <el-radio label="before">餐前</el-radio>
              <el-radio label="after">餐后</el-radio>
            </el-radio-group>
          </el-form-item>
          <el-form-item label="开始日期" prop="startDate">
            <el-date-picker v-model="form.startDate" class="full-width" type="date" value-format="yyyy-MM-dd" placeholder="开始日期"></el-date-picker>
          </el-form-item>
          <el-form-item label="结束日期" prop="endDate">
            <el-date-picker v-model="form.endDate" class="full-width" type="date" value-format="yyyy-MM-dd" placeholder="结束日期"></el-date-picker>
          </el-form-item>
          <el-form-item label="药品有效期" prop="expiryDate">
            <el-date-picker v-model="form.expiryDate" class="full-width" type="date" value-format="yyyy-MM-dd" placeholder="包装标示有效期"></el-date-picker>
          </el-form-item>
        </div>

        <el-form-item label="服药时间" prop="times">
          <div v-for="(time, index) in form.times" :key="index" class="time-entry">
            <el-time-select
              v-model="form.times[index]"
              :picker-options="{ start: '00:00', step: '00:05', end: '23:55' }"
              placeholder="选择时点">
            </el-time-select>
            <el-button v-if="form.times.length > 1" type="text" icon="el-icon-delete" @click="removeTime(index)">移除</el-button>
          </div>
          <el-button type="text" icon="el-icon-plus" @click="addTime">增加每日服药时点</el-button>
          <div class="form-tip">同一计划可设置多个服药时间，后台会据此生成每日任务。</div>
        </el-form-item>
      </el-form>
      <span slot="footer">
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="savePlan">保存计划</el-button>
      </span>
    </el-dialog>
  </div>
</template>

<script>
import BarcodeScanner from '@/components/BarcodeScanner'
import { get, patch, post } from '@/services/api'
import { idOf, listFrom, todayText } from '@/utils/data'
import { getCurrentUser } from '@/utils/session'

function emptyForm () {
  var today = todayText()
  return {
    patientId: '',
    medicineId: '',
    medicineName: '',
    specification: '',
    dose: '',
    times: ['08:00'],
    startDate: today,
    endDate: '',
    mealTiming: 'after',
    expiryDate: '',
    barcode: ''
  }
}

export default {
  name: 'Plans',
  components: { BarcodeScanner: BarcodeScanner },
  data: function () {
    var endAfterStart = function (rule, value, callback) {
      if (value && this.form.startDate && value < this.form.startDate) callback(new Error('结束日期不能早于开始日期'))
      else callback()
    }.bind(this)
    var expiryValidator = function (rule, value, callback) {
      if (value && this.form.startDate && value < this.form.startDate) callback(new Error('有效期不能早于计划开始日期'))
      else callback()
    }.bind(this)
    return {
      user: getCurrentUser() || {},
      plans: [],
      elders: [],
      medicines: [],
      selectedElderId: '',
      statusFilter: '',
      loading: false,
      saving: false,
      dialogVisible: false,
      editingId: '',
      form: emptyForm(),
      rules: {
        medicineName: [{ required: true, message: '请输入药品名称', trigger: 'blur' }],
        specification: [{ required: true, message: '请输入药品规格', trigger: 'blur' }],
        dose: [{ required: true, message: '请输入每次用量', trigger: 'blur' }],
        startDate: [{ required: true, message: '请选择开始日期', trigger: 'change' }],
        endDate: [
          { required: true, message: '请选择结束日期', trigger: 'change' },
          { validator: endAfterStart, trigger: 'change' }
        ],
        mealTiming: [{ required: true, message: '请选择餐前或餐后', trigger: 'change' }],
        expiryDate: [
          { required: true, message: '请选择药品有效期', trigger: 'change' },
          { validator: expiryValidator, trigger: 'change' }
        ],
        times: [{
          validator: function (rule, value, callback) {
            if (!value || !value.length || value.some(function (item) { return !item })) callback(new Error('至少设置一个完整服药时点'))
            else if (value.length > 24) callback(new Error('每个计划最多设置24个服药时点'))
            else if (new Set(value).size !== value.length) callback(new Error('服药时点不能重复'))
            else callback()
          },
          trigger: 'change'
        }]
      }
    }
  },
  computed: {
    isChild: function () { return this.user.role === 'child' },
    activeElderId: function () { return this.isChild ? this.selectedElderId : this.user.id }
  },
  created: function () {
    this.loadMedicines()
    if (this.isChild) this.loadElders()
    else this.loadPlans()
  },
  methods: {
    valueOf: function (row, a, b) { return row[a] || row[b] || '' },
    normalizePlanStatus: function (status) {
      var map = { '有效': 'active', '已停用': 'inactive', '已归档': 'archived', disabled: 'inactive' }
      return map[status] || status || 'active'
    },
    planStatusLabel: function (status) {
      return { active: '有效', inactive: '已停用', archived: '已归档' }[this.normalizePlanStatus(status)] || status
    },
    planStatusType: function (status) {
      return { active: 'success', inactive: 'warning', archived: 'info' }[this.normalizePlanStatus(status)] || 'info'
    },
    mealLabel: function (value) {
      return { before: '餐前', after: '餐后', '餐前': '餐前', '餐后': '餐后' }[value] || value || '-'
    },
    timeText: function (row) {
      var times = row.times || row.medicationTimes || row.medication_times || []
      if (typeof times === 'string') return times
      return times.map(function (item) { return typeof item === 'string' ? item.slice(0, 5) : (item.takeTime || item.time || item.medicationTime || '').slice(0, 5) }).join('、') || '-'
    },
    loadElders: function () {
      get('/family/relations').then(function (data) {
        var relations = listFrom(data, ['relations', 'items'])
        this.elders = relations.filter(function (item) {
          var status = item.status || item.relationStatus
          return ['accepted', 'active', '已绑定', '已同意', 1].indexOf(status) !== -1
        }).map(function (item) {
          var elder = item.elder || item.patient || {}
          return {
            id: elder.id || item.elderId || item.elder_id,
            name: elder.name || item.elderName || item.elder_name || '老人',
            phone: elder.phone || item.elderPhone || item.elder_phone || ''
          }
        })
        if (this.elders.length && !this.selectedElderId) {
          this.selectedElderId = this.elders[0].id
          this.loadPlans()
        }
      }.bind(this)).catch(function (error) { this.$message.error(error.message) }.bind(this))
    },
    loadMedicines: function () {
      get('/medicines').then(function (data) {
        this.medicines = listFrom(data, ['medicines', 'items']).map(function (item) {
          return Object.assign({}, item, {
            name: item.name || item.medicineName || item.medicine_name,
            specification: item.specification || item.spec || '',
            barcode: item.barcode || item.barCode || ''
          })
        })
      }.bind(this)).catch(function () {})
    },
    loadPlans: function () {
      if (!this.activeElderId) {
        this.plans = []
        return
      }
      this.loading = true
      var params = { elderId: this.activeElderId }
      if (this.statusFilter) params.status = this.statusFilter
      get('/plans', params).then(function (data) {
        this.plans = listFrom(data, ['plans', 'items'])
      }.bind(this)).catch(function (error) {
        this.$message.error(error.message)
      }.bind(this)).finally(function () {
        this.loading = false
      }.bind(this))
    },
    searchMedicines: function (query, callback) {
      var keyword = String(query || '').toLowerCase()
      callback(this.medicines.filter(function (item) {
        return !keyword || String(item.name || '').toLowerCase().indexOf(keyword) !== -1
      }).slice(0, 12))
    },
    selectMedicine: function (medicine) {
      this.form.medicineId = idOf(medicine)
      this.form.medicineName = medicine.name
      this.form.specification = medicine.specification || this.form.specification
      this.form.barcode = medicine.barcode || this.form.barcode
    },
    lookupBarcode: function (barcode) {
      var local = this.medicines.find(function (item) { return String(item.barcode) === String(barcode) })
      if (local) {
        this.selectMedicine(local)
        this.$message.success('已带入药品基础信息')
        return
      }
      get('/medicines', { search: barcode }).then(function (data) {
        var rows = listFrom(data, ['medicines', 'items'])
        var found = rows.find(function (item) { return String(item.barcode || '') === String(barcode) }) || (data && data.medicine)
        if (!found) {
          this.$message.info('基础药品库未找到该条码，请手工录入')
          return
        }
        this.selectMedicine(Object.assign({}, found, {
          name: found.name || found.medicineName || found.medicine_name,
          specification: found.specification || found.spec || '',
          barcode: found.barcode || barcode
        }))
        this.$message.success('已带入药品基础信息')
      }.bind(this)).catch(function (error) {
        this.$message.warning(error.message + '，可继续手工录入')
      }.bind(this))
    },
    openCreate: function () {
      this.editingId = ''
      this.form = emptyForm()
      this.form.patientId = this.activeElderId
      this.dialogVisible = true
    },
    openEdit: function (row) {
      this.editingId = idOf(row)
      var times = row.times || row.medicationTimes || row.medication_times || []
      if (typeof times === 'string') times = times.split(',').map(function (item) { return item.trim().slice(0, 5) })
      else times = times.map(function (item) { return (typeof item === 'string' ? item : (item.takeTime || item.time || item.medicationTime || '')).slice(0, 5) })
      this.form = {
        patientId: this.activeElderId,
        medicineId: row.medicineId || row.medicine_id || '',
        medicineName: this.valueOf(row, 'medicineName', 'medicine_name'),
        specification: this.valueOf(row, 'specification', 'medicineSpecification'),
        dose: row.dose || row.dosage || '',
        times: times.length ? times : ['08:00'],
        startDate: this.valueOf(row, 'startDate', 'start_date'),
        endDate: this.valueOf(row, 'endDate', 'end_date'),
        mealTiming: this.valueOf(row, 'mealTiming', 'meal_timing') || 'after',
        expiryDate: this.valueOf(row, 'expiryDate', 'expiry_date'),
        barcode: row.barcode || ''
      }
      this.dialogVisible = true
    },
    addTime: function () {
      if (this.form.times.length >= 24) {
        this.$message.warning('每个计划最多设置24个服药时点')
        return
      }
      this.form.times.push('')
    },
    removeTime: function (index) {
      this.form.times.splice(index, 1)
    },
    savePlan: function () {
      this.$refs.planForm.validate(function (valid) {
        if (!valid) return
        var payload = Object.assign({}, this.form, { elderId: this.activeElderId })
        delete payload.patientId
        this.saving = true
        var request = this.editingId ? patch('/plans/' + this.editingId, payload) : post('/plans', payload)
        request.then(function () {
          this.$message.success(this.editingId ? '计划已更新' : '计划已创建')
          this.dialogVisible = false
          this.loadPlans()
        }.bind(this)).catch(function (error) {
          this.$message.error(error.message)
        }.bind(this)).finally(function () {
          this.saving = false
        }.bind(this))
      }.bind(this))
    },
    changeStatus: function (row, action) {
      var verb = action === 'disable' ? '停用' : '归档'
      this.$confirm('确认' + verb + '“' + this.valueOf(row, 'medicineName', 'medicine_name') + '”计划？', verb + '计划', {
        type: 'warning'
      }).then(function () {
        return post('/plans/' + idOf(row) + '/' + action)
      }).then(function () {
        this.$message.success('计划已' + verb)
        this.loadPlans()
      }.bind(this)).catch(function (error) {
        if (error && error !== 'cancel' && error !== 'close') this.$message.error(error.message)
      }.bind(this))
    },
    stopEditing: function () {
      if (this.$refs.planForm) this.$refs.planForm.clearValidate()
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

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 14px;
}

.full-width {
  width: 100%;
}

.time-entry {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
}

@media (max-width: 680px) {
  .form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
